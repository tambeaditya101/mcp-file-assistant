"""MCP client wrapper for the File Assistant.

The matching agent should use this module for all filesystem operations. This
client does not import filesystem business logic; it only communicates through
an MCP session.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import json
import logging
import sys
from typing import Any, Protocol


logger = logging.getLogger(__name__)

MCP_CLIENT_ERROR = "MCP_CLIENT_ERROR"


class McpSession(Protocol):
    """Protocol for the subset of MCP ClientSession methods used here."""

    async def initialize(self) -> Any:
        ...

    async def list_tools(self) -> Any:
        ...

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        ...


class MCPFileAssistantClient:
    """Small client API for discovering and invoking MCP filesystem tools."""

    def __init__(self, session: McpSession | None = None) -> None:
        self._session = session
        self._initialized = False

    async def initialize(self) -> dict[str, Any]:
        """Initialize the MCP session."""
        if self._session is None:
            return _client_error(
                "MCP session is not configured.",
                {"operation": "initialize"},
            )

        try:
            await self._session.initialize()
        except Exception as exc:  # noqa: BLE001 - client boundary structures failures
            logger.exception("Failed to initialize MCP client session")
            return _client_error(
                "Failed to initialize MCP client session.",
                {"operation": "initialize", "reason": str(exc)},
            )

        self._initialized = True
        logger.info("Initialized MCP client session")
        return _success({"initialized": True}, {"operation": "initialize"})

    async def discover_tools(self) -> dict[str, Any]:
        """Discover tools exposed by the MCP server."""
        session_error = self._require_session("discover_tools")
        if session_error:
            return session_error

        try:
            result = await self._session.list_tools()  # type: ignore[union-attr]
            tools = [_normalize_tool(tool) for tool in _get_attr_or_key(result, "tools", [])]
        except Exception as exc:  # noqa: BLE001 - client boundary structures failures
            logger.exception("Failed to discover MCP tools")
            return _client_error(
                "Failed to discover MCP tools.",
                {"operation": "discover_tools", "reason": str(exc)},
            )

        logger.info("Discovered %s MCP tools", len(tools))
        return _success({"tools": tools}, {"count": len(tools)})

    async def invoke_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Invoke a named MCP tool and normalize the response."""
        if not tool_name or not tool_name.strip():
            return _client_error(
                "Tool name must not be empty.",
                {"operation": "invoke_tool", "tool": tool_name},
            )

        session_error = self._require_session("invoke_tool")
        if session_error:
            return session_error

        try:
            result = await self._session.call_tool(  # type: ignore[union-attr]
                tool_name,
                arguments=arguments or {},
            )
        except Exception as exc:  # noqa: BLE001 - client boundary structures failures
            logger.exception("Failed to invoke MCP tool: %s", tool_name)
            return _client_error(
                "Failed to invoke MCP tool.",
                {
                    "operation": "invoke_tool",
                    "tool": tool_name,
                    "reason": str(exc),
                },
            )

        logger.info("Invoked MCP tool: %s", tool_name)
        return _normalize_tool_result(tool_name, result)

    def _require_session(self, operation: str) -> dict[str, Any] | None:
        if self._session is None:
            return _client_error(
                "MCP session is not configured.",
                {"operation": operation},
            )
        return None


@asynccontextmanager
async def stdio_file_assistant_client(
    command: str | None = None,
    args: list[str] | None = None,
    env: dict[str, str] | None = None,
) -> AsyncIterator[MCPFileAssistantClient]:
    """Create a real MCP client connected to the filesystem server over stdio."""
    try:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
    except ImportError as exc:
        raise RuntimeError(
            "The official Python MCP SDK is required. "
            "Install dependencies with `pip install -r requirements.txt`."
        ) from exc

    server_params = StdioServerParameters(
        command=command or sys.executable,
        args=args or ["filesystem_mcp_server.py"],
        env=env,
    )

    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            client = MCPFileAssistantClient(session)
            init_response = await client.initialize()
            if not init_response["success"]:
                raise RuntimeError(init_response["error"]["message"])
            yield client


def _normalize_tool(tool: Any) -> dict[str, Any]:
    return {
        "name": _get_attr_or_key(tool, "name"),
        "description": _get_attr_or_key(tool, "description"),
        "input_schema": _get_attr_or_key(
            tool,
            "inputSchema",
            _get_attr_or_key(tool, "input_schema"),
        ),
    }


def _normalize_tool_result(tool_name: str, result: Any) -> dict[str, Any]:
    if isinstance(result, dict):
        return _ensure_response_envelope(result, tool_name)

    structured = _get_attr_or_key(
        result,
        "structuredContent",
        _get_attr_or_key(result, "structured_content"),
    )
    if structured is not None:
        if isinstance(structured, dict):
            return _ensure_response_envelope(structured, tool_name)
        return _success(structured, {"tool": tool_name})

    if bool(_get_attr_or_key(result, "isError", False)):
        return _client_error(
            "MCP tool returned an error.",
            {"operation": "invoke_tool", "tool": tool_name, "content": _extract_text(result)},
        )

    text = _extract_text(result)
    if text:
        try:
            decoded = json.loads(text)
        except json.JSONDecodeError:
            return _success({"content": text}, {"tool": tool_name})
        if isinstance(decoded, dict):
            return _ensure_response_envelope(decoded, tool_name)
        return _success(decoded, {"tool": tool_name})

    return _success(None, {"tool": tool_name})


def _ensure_response_envelope(payload: dict[str, Any], tool_name: str) -> dict[str, Any]:
    if {"success", "data", "metadata", "error"}.issubset(payload):
        return payload
    return _success(payload, {"tool": tool_name})


def _extract_text(result: Any) -> str | None:
    content_items = _get_attr_or_key(result, "content", [])
    for item in content_items or []:
        text = _get_attr_or_key(item, "text")
        if text is not None:
            return str(text)
    return None


def _get_attr_or_key(value: Any, key: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def _success(data: Any, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "success": True,
        "data": data,
        "metadata": metadata or {},
        "error": None,
    }


def _client_error(
    message: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "success": False,
        "data": None,
        "metadata": {},
        "error": {
            "code": MCP_CLIENT_ERROR,
            "message": message,
            "details": details or {},
        },
    }
