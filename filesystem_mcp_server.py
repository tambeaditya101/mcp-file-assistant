"""Filesystem MCP server.

This module exposes filesystem business logic as MCP tools while keeping the
server layer thin. File parsing, validation, and filesystem operations remain
in ``fs_tools.py``.
"""

from __future__ import annotations

from collections.abc import Callable
import logging
from typing import Any, Protocol

from config import get_settings
from fs_tools import ErrorCode
import fs_tools


logger = logging.getLogger(__name__)


class McpServer(Protocol):
    """Small protocol covering the FastMCP methods this module uses."""

    def tool(self) -> Callable[[Callable[..., dict[str, Any]]], Callable[..., dict[str, Any]]]:
        ...

    def run(self) -> Any:
        ...


def configure_logging() -> None:
    """Configure application logging from settings."""
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )


def create_mcp_server() -> McpServer:
    """Create and register the real FastMCP server."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:
        raise RuntimeError(
            "The official Python MCP SDK is required. "
            "Install dependencies with `pip install -r requirements.txt`."
        ) from exc

    settings = get_settings()
    server = FastMCP(settings.mcp_server_name)
    return register_tools(server)


def register_tools(server: McpServer) -> McpServer:
    """Register filesystem capabilities as MCP tools."""

    @server.tool()
    def read_file(filepath: str) -> dict[str, Any]:
        """Read TXT, PDF, or DOCX file content."""
        logger.info("MCP tool invoked: read_file")
        return _invoke_tool("read_file", fs_tools.read_file, filepath)

    @server.tool()
    def write_file(
        filepath: str,
        content: str,
        overwrite: bool = True,
    ) -> dict[str, Any]:
        """Write text content to a file."""
        logger.info("MCP tool invoked: write_file")
        return _invoke_tool("write_file", fs_tools.write_file, filepath, content, overwrite)

    @server.tool()
    def list_files(
        directory: str,
        extension: str | None = None,
        recursive: bool = False,
    ) -> dict[str, Any]:
        """List files in a directory."""
        logger.info("MCP tool invoked: list_files")
        return _invoke_tool(
            "list_files",
            fs_tools.list_files,
            directory,
            extension,
            recursive,
        )

    @server.tool()
    def search_in_file(filepath: str, keyword: str) -> dict[str, Any]:
        """Search for a keyword in a supported file."""
        logger.info("MCP tool invoked: search_in_file")
        return _invoke_tool("search_in_file", fs_tools.search_in_file, filepath, keyword)

    @server.tool()
    def watch_directory(
        directory: str,
        timeout_seconds: float = 1.0,
        recursive: bool = False,
    ) -> dict[str, Any]:
        """Watch a directory for created, modified, and deleted files."""
        logger.info("MCP tool invoked: watch_directory")
        return _invoke_tool(
            "watch_directory",
            fs_tools.watch_directory,
            directory,
            timeout_seconds,
            recursive,
        )

    @server.tool()
    def batch_process(filepaths: list[str]) -> dict[str, Any]:
        """Process multiple files and preserve one result per file."""
        logger.info("MCP tool invoked: batch_process")
        return _invoke_tool("batch_process", fs_tools.batch_process, filepaths)

    logger.info("Registered filesystem MCP tools")
    return server


def run_server() -> None:
    """Start the configured MCP server."""
    configure_logging()
    server = create_mcp_server()
    logger.info("Starting filesystem MCP server")
    server.run()


def _invoke_tool(
    tool_name: str,
    function: Callable[..., dict[str, Any]],
    *args: Any,
) -> dict[str, Any]:
    try:
        return function(*args)
    except Exception as exc:  # noqa: BLE001 - server boundary must structure errors
        logger.exception("Unhandled error while executing MCP tool: %s", tool_name)
        return {
            "success": False,
            "data": None,
            "metadata": {"tool": tool_name},
            "error": {
                "code": ErrorCode.MCP_SERVER_ERROR.value,
                "message": "Unhandled server error while executing MCP tool.",
                "details": {"reason": str(exc)},
            },
        }


if __name__ == "__main__":
    run_server()
