"""Demo script for the MCP File Assistant.

The demo uses an in-memory FastMCP-compatible server and MCP-client-like
session so it can run without installing the MCP SDK. The matching agent still
talks only through the MCP client wrapper.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
import shutil
import tempfile
from typing import Any

import filesystem_mcp_server
from matching_agent import MatchingAgent
from mcp_client import MCPFileAssistantClient


class DemoFastMCP:
    """Minimal FastMCP-compatible tool registry for local demos."""

    def __init__(self) -> None:
        self.tools: dict[str, Callable[..., dict[str, Any]]] = {}

    def tool(self) -> Callable[[Callable[..., dict[str, Any]]], Callable[..., dict[str, Any]]]:
        def decorator(function: Callable[..., dict[str, Any]]) -> Callable[..., dict[str, Any]]:
            self.tools[function.__name__] = function
            return function

        return decorator

    def run(self) -> None:
        return None


class DemoSession:
    """Small MCP-session-like adapter over the registered demo server tools."""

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


async def main() -> None:
    example_resume_dir = Path("examples/resumes")
    prompts = Path("examples/prompts.txt").read_text(encoding="utf-8").splitlines()

    with tempfile.TemporaryDirectory(prefix="mcp-file-assistant-demo-") as temp_dir:
        resume_dir = Path(temp_dir) / "resumes"
        shutil.copytree(example_resume_dir, resume_dir)

        server = DemoFastMCP()
        filesystem_mcp_server.register_tools(server)
        client = MCPFileAssistantClient(DemoSession(server.tools))
        await client.initialize()
        agent = MatchingAgent(client, resume_directory=resume_dir)

        print("MCP File Assistant Demo")
        print(f"Resume directory: {resume_dir}")
        for prompt in prompts:
            if not prompt.strip():
                continue
            response = await agent.handle_prompt(prompt)
            print(f"\nPrompt: {prompt}")
            print(f"Success: {response['success']}")
            print(f"Metadata: {response['metadata']}")

            if response["success"] and "summary_path" in response["data"]:
                print(f"Summary file: {response['data']['summary_path']}")


if __name__ == "__main__":
    asyncio.run(main())

