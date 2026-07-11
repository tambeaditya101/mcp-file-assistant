import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

import filesystem_mcp_server
from matching_agent import MatchingAgent
from mcp_client import MCPFileAssistantClient


class InMemoryFastMCP:
    def __init__(self) -> None:
        self.tools: dict[str, Callable[..., dict[str, Any]]] = {}

    def tool(self) -> Callable[[Callable[..., dict[str, Any]]], Callable[..., dict[str, Any]]]:
        def decorator(function: Callable[..., dict[str, Any]]) -> Callable[..., dict[str, Any]]:
            self.tools[function.__name__] = function
            return function

        return decorator

    def run(self) -> None:
        return None


class InMemorySession:
    def __init__(self, tools: dict[str, Callable[..., dict[str, Any]]]) -> None:
        self._tools = tools

    async def initialize(self) -> None:
        return None

    async def list_tools(self) -> Any:
        return {
            "tools": [
                {"name": name, "description": function.__doc__, "inputSchema": {}}
                for name, function in sorted(self._tools.items())
            ]
        }

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return self._tools[name](**(arguments or {}))


def run(coro: Any) -> Any:
    return asyncio.run(coro)


def build_client() -> MCPFileAssistantClient:
    server = InMemoryFastMCP()
    filesystem_mcp_server.register_tools(server)
    return MCPFileAssistantClient(InMemorySession(server.tools))


def test_client_discovers_registered_filesystem_tools() -> None:
    client = build_client()

    run(client.initialize())
    response = run(client.discover_tools())

    assert response["success"] is True
    tool_names = {tool["name"] for tool in response["data"]["tools"]}
    assert {
        "read_file",
        "write_file",
        "list_files",
        "search_in_file",
        "watch_directory",
        "batch_process",
    }.issubset(tool_names)


def test_agent_reads_resumes_through_registered_mcp_tools(tmp_path: Path) -> None:
    (tmp_path / "resume_john.txt").write_text("Python developer", encoding="utf-8")
    (tmp_path / "resume_jane.txt").write_text("Data analyst", encoding="utf-8")
    (tmp_path / "notes.md").write_text("unsupported", encoding="utf-8")
    client = build_client()
    agent = MatchingAgent(client, resume_directory=tmp_path)

    run(client.initialize())
    response = run(agent.handle_prompt("Read all resumes"))

    assert response["success"] is True
    assert response["metadata"]["total_files"] == 2
    assert response["metadata"]["successes"] == 2


def test_agent_searches_resumes_through_registered_mcp_tools(tmp_path: Path) -> None:
    (tmp_path / "resume_john.txt").write_text("Python developer", encoding="utf-8")
    (tmp_path / "resume_jane.txt").write_text("Data analyst", encoding="utf-8")
    client = build_client()
    agent = MatchingAgent(client, resume_directory=tmp_path)

    run(client.initialize())
    response = run(agent.handle_prompt("Find resumes mentioning Python"))

    assert response["success"] is True
    assert response["metadata"]["searched_files"] == 2
    assert response["metadata"]["matched_files"] == 1


def test_agent_creates_summary_through_registered_mcp_tools(tmp_path: Path) -> None:
    source = tmp_path / "resume_john.txt"
    source.write_text(
        "Python developer. Built MCP tooling. Writes clean tests.",
        encoding="utf-8",
    )
    client = build_client()
    agent = MatchingAgent(client, resume_directory=tmp_path)

    run(client.initialize())
    response = run(agent.handle_prompt("Create summary for resume_john.txt"))

    summary_path = tmp_path / "resume_john_summary.txt"
    assert response["success"] is True
    assert summary_path.exists()
    assert "Resume Summary" in summary_path.read_text(encoding="utf-8")


def test_batch_process_through_registered_mcp_tool(tmp_path: Path) -> None:
    valid = tmp_path / "valid.txt"
    unsupported = tmp_path / "unsupported.md"
    valid.write_text("valid", encoding="utf-8")
    unsupported.write_text("unsupported", encoding="utf-8")
    client = build_client()

    run(client.initialize())
    response = run(
        client.invoke_tool(
            "batch_process",
            {"filepaths": [str(valid), str(unsupported), str(tmp_path / "missing.txt")]},
        )
    )

    assert response["success"] is True
    assert response["metadata"]["total_files"] == 3
    assert response["metadata"]["successes"] == 1
    assert response["metadata"]["failures"] == 2

