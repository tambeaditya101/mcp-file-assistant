import asyncio
import importlib.util
from types import SimpleNamespace
from typing import Any

import pytest

import mcp_client


class FakeSession:
    def __init__(self) -> None:
        self.initialized = False
        self.called_tools: list[tuple[str, dict[str, Any]]] = []
        self.tools_result = SimpleNamespace(
            tools=[
                SimpleNamespace(
                    name="read_file",
                    description="Read a file",
                    inputSchema={"type": "object"},
                ),
                {"name": "list_files", "description": "List files", "inputSchema": {}},
            ]
        )
        self.tool_result: Any = SimpleNamespace(
            structuredContent={
                "success": True,
                "data": {"content": "hello"},
                "metadata": {"filename": "resume.txt"},
                "error": None,
            }
        )

    async def initialize(self) -> None:
        self.initialized = True

    async def list_tools(self) -> Any:
        return self.tools_result

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        self.called_tools.append((name, arguments or {}))
        return self.tool_result


class BrokenSession(FakeSession):
    async def list_tools(self) -> Any:
        raise RuntimeError("server unavailable")

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        raise RuntimeError("call failed")


def run(coro: Any) -> Any:
    return asyncio.run(coro)


def test_initialize_marks_session_initialized() -> None:
    session = FakeSession()
    client = mcp_client.MCPFileAssistantClient(session)

    response = run(client.initialize())

    assert response["success"] is True
    assert session.initialized is True


def test_discover_tools_normalizes_tool_metadata() -> None:
    client = mcp_client.MCPFileAssistantClient(FakeSession())

    response = run(client.discover_tools())

    assert response["success"] is True
    assert response["metadata"]["count"] == 2
    assert response["data"]["tools"][0]["name"] == "read_file"
    assert response["data"]["tools"][1]["name"] == "list_files"


def test_invoke_tool_calls_session_and_returns_structured_content() -> None:
    session = FakeSession()
    client = mcp_client.MCPFileAssistantClient(session)

    response = run(client.invoke_tool("read_file", {"filepath": "resume.txt"}))

    assert response["success"] is True
    assert response["data"]["content"] == "hello"
    assert session.called_tools == [("read_file", {"filepath": "resume.txt"})]


def test_invoke_tool_can_call_watch_directory() -> None:
    session = FakeSession()
    session.tool_result = {
        "success": True,
        "data": {"events": []},
        "metadata": {"event_count": 0},
        "error": None,
    }
    client = mcp_client.MCPFileAssistantClient(session)

    response = run(
        client.invoke_tool(
            "watch_directory",
            {"directory": "data/watch", "timeout_seconds": 0.1},
        )
    )

    assert response["success"] is True
    assert session.called_tools == [
        ("watch_directory", {"directory": "data/watch", "timeout_seconds": 0.1})
    ]


def test_invoke_tool_can_call_batch_process() -> None:
    session = FakeSession()
    session.tool_result = {
        "success": True,
        "data": {"results": []},
        "metadata": {"total_files": 0, "successes": 0, "failures": 0},
        "error": None,
    }
    client = mcp_client.MCPFileAssistantClient(session)

    response = run(
        client.invoke_tool(
            "batch_process",
            {"filepaths": ["one.txt", "two.txt"]},
        )
    )

    assert response["success"] is True
    assert session.called_tools == [
        ("batch_process", {"filepaths": ["one.txt", "two.txt"]})
    ]


def test_invoke_tool_rejects_empty_tool_name() -> None:
    client = mcp_client.MCPFileAssistantClient(FakeSession())

    response = run(client.invoke_tool(" ", {}))

    assert response["success"] is False
    assert response["error"]["code"] == "MCP_CLIENT_ERROR"


def test_discover_tools_handles_transport_failure() -> None:
    client = mcp_client.MCPFileAssistantClient(BrokenSession())

    response = run(client.discover_tools())

    assert response["success"] is False
    assert response["error"]["code"] == "MCP_CLIENT_ERROR"
    assert "server unavailable" in response["error"]["details"]["reason"]


def test_invoke_tool_handles_transport_failure() -> None:
    client = mcp_client.MCPFileAssistantClient(BrokenSession())

    response = run(client.invoke_tool("read_file", {"filepath": "resume.txt"}))

    assert response["success"] is False
    assert response["error"]["code"] == "MCP_CLIENT_ERROR"
    assert response["error"]["details"]["tool"] == "read_file"


def test_invoke_tool_decodes_json_text_content() -> None:
    session = FakeSession()
    session.tool_result = SimpleNamespace(
        content=[
            SimpleNamespace(
                text='{"success": true, "data": {"written": true}, "metadata": {}, "error": null}'
            )
        ]
    )
    client = mcp_client.MCPFileAssistantClient(session)

    response = run(client.invoke_tool("write_file", {"filepath": "summary.txt"}))

    assert response["success"] is True
    assert response["data"]["written"] is True


def test_invoke_tool_converts_mcp_error_result() -> None:
    session = FakeSession()
    session.tool_result = SimpleNamespace(
        isError=True,
        content=[SimpleNamespace(text="tool failed")],
    )
    client = mcp_client.MCPFileAssistantClient(session)

    response = run(client.invoke_tool("read_file", {"filepath": "missing.txt"}))

    assert response["success"] is False
    assert response["error"]["code"] == "MCP_CLIENT_ERROR"
    assert response["error"]["details"]["content"] == "tool failed"


def test_client_without_session_returns_structured_error() -> None:
    client = mcp_client.MCPFileAssistantClient()

    response = run(client.discover_tools())

    assert response["success"] is False
    assert response["error"]["code"] == "MCP_CLIENT_ERROR"


def test_stdio_client_requires_sdk_when_uninstalled() -> None:
    if importlib.util.find_spec("mcp") is not None:
        pytest.skip("MCP SDK is installed; missing-SDK path is not applicable.")

    async def attempt_connection() -> None:
        async with mcp_client.stdio_file_assistant_client():
            pass

    with pytest.raises(RuntimeError, match="official Python MCP SDK"):
        run(attempt_connection())
