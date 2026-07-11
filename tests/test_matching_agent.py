import asyncio
from pathlib import Path
from typing import Any

from matching_agent import MatchingAgent


class FakeMCPClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.files = [
            {
                "filename": "resume_john.txt",
                "absolute_path": "/resumes/resume_john.txt",
                "extension": ".txt",
            },
            {
                "filename": "resume_jane.pdf",
                "absolute_path": "/resumes/resume_jane.pdf",
                "extension": ".pdf",
            },
            {
                "filename": "notes.md",
                "absolute_path": "/resumes/notes.md",
                "extension": ".md",
            },
        ]

    async def invoke_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        args = arguments or {}
        self.calls.append((tool_name, args))
        if tool_name == "list_files":
            return {
                "success": True,
                "data": {"files": self.files},
                "metadata": {"count": len(self.files)},
                "error": None,
            }
        if tool_name == "read_file":
            return {
                "success": True,
                "data": {
                    "content": (
                        "Python developer. Built document processing systems. "
                        "Worked with MCP integrations."
                    )
                },
                "metadata": {"filename": Path(args["filepath"]).name},
                "error": None,
            }
        if tool_name == "search_in_file":
            match_count = 1 if "john" in args["filepath"] else 0
            return {
                "success": True,
                "data": {"matches": [{"line_number": 1, "snippet": "Python developer"}]}
                if match_count
                else {"matches": []},
                "metadata": {"match_count": match_count},
                "error": None,
            }
        if tool_name == "write_file":
            return {
                "success": True,
                "data": {"written": True},
                "metadata": {"filename": Path(args["filepath"]).name},
                "error": None,
            }
        raise AssertionError(f"Unexpected tool: {tool_name}")


def run(coro: Any) -> Any:
    return asyncio.run(coro)


def test_plan_read_all_resumes_maps_to_expected_tools() -> None:
    agent = MatchingAgent(FakeMCPClient(), resume_directory="/resumes")

    response = agent.plan_prompt("Read all resumes")

    assert response["success"] is True
    plan = response["data"]["plan"]
    assert plan["intent"] == "read_all_resumes"
    assert [step["tool"] for step in plan["steps"]] == ["list_files", "read_file"]


def test_read_all_resumes_invokes_only_mcp_client_tools() -> None:
    client = FakeMCPClient()
    agent = MatchingAgent(client, resume_directory="/resumes")

    response = run(agent.handle_prompt("Read all resumes"))

    assert response["success"] is True
    assert [call[0] for call in client.calls] == ["list_files", "read_file", "read_file"]
    assert response["metadata"]["total_files"] == 2


def test_find_resumes_mentioning_keyword_invokes_search_for_supported_files() -> None:
    client = FakeMCPClient()
    agent = MatchingAgent(client, resume_directory="/resumes")

    response = run(agent.handle_prompt("Find resumes mentioning Python"))

    assert response["success"] is True
    assert [call[0] for call in client.calls] == [
        "list_files",
        "search_in_file",
        "search_in_file",
    ]
    assert client.calls[1][1]["keyword"] == "python"
    assert response["metadata"]["matched_files"] == 1


def test_create_summary_reads_and_writes_through_mcp_client() -> None:
    client = FakeMCPClient()
    agent = MatchingAgent(client, resume_directory="/resumes")

    response = run(agent.handle_prompt("Create summary for resume_john.pdf"))

    assert response["success"] is True
    assert [call[0] for call in client.calls] == ["read_file", "write_file"]
    assert client.calls[0][1]["filepath"] == "/resumes/resume_john.pdf"
    assert client.calls[1][1]["filepath"] == "/resumes/resume_john_summary.txt"
    assert "Resume Summary" in client.calls[1][1]["content"]


def test_unsupported_prompt_returns_agent_error() -> None:
    agent = MatchingAgent(FakeMCPClient(), resume_directory="/resumes")

    response = run(agent.handle_prompt("Tell me a joke"))

    assert response["success"] is False
    assert response["error"]["code"] == "AGENT_ERROR"


def test_matching_agent_does_not_import_filesystem_tools() -> None:
    source = Path("matching_agent.py").read_text(encoding="utf-8")

    assert "import fs_tools" not in source
    assert "from fs_tools" not in source
    assert "from tools" not in source

