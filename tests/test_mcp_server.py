from collections.abc import Callable
import importlib.util
from typing import Any

import pytest

import filesystem_mcp_server


class FakeFastMCP:
    def __init__(self) -> None:
        self.tools: dict[str, Callable[..., dict[str, Any]]] = {}
        self.started = False

    def tool(self) -> Callable[[Callable[..., dict[str, Any]]], Callable[..., dict[str, Any]]]:
        def decorator(function: Callable[..., dict[str, Any]]) -> Callable[..., dict[str, Any]]:
            self.tools[function.__name__] = function
            return function

        return decorator

    def run(self) -> None:
        self.started = True


def test_register_tools_exposes_phase_two_filesystem_tools() -> None:
    server = FakeFastMCP()

    returned_server = filesystem_mcp_server.register_tools(server)

    assert returned_server is server
    assert set(server.tools) == {
        "read_file",
        "write_file",
        "list_files",
        "search_in_file",
        "watch_directory",
        "batch_process",
    }


def test_registered_read_file_tool_calls_service_layer(monkeypatch: pytest.MonkeyPatch) -> None:
    server = FakeFastMCP()
    filesystem_mcp_server.register_tools(server)
    expected = {"success": True, "data": {"content": "hello"}, "metadata": {}, "error": None}

    def fake_read_file(filepath: str) -> dict[str, Any]:
        assert filepath == "resume.txt"
        return expected

    monkeypatch.setattr(filesystem_mcp_server.fs_tools, "read_file", fake_read_file)

    assert server.tools["read_file"]("resume.txt") == expected


def test_registered_write_file_tool_calls_service_layer(monkeypatch: pytest.MonkeyPatch) -> None:
    server = FakeFastMCP()
    filesystem_mcp_server.register_tools(server)
    expected = {"success": True, "data": {"written": True}, "metadata": {}, "error": None}

    def fake_write_file(filepath: str, content: str, overwrite: bool = True) -> dict[str, Any]:
        assert filepath == "summary.txt"
        assert content == "content"
        assert overwrite is False
        return expected

    monkeypatch.setattr(filesystem_mcp_server.fs_tools, "write_file", fake_write_file)

    assert server.tools["write_file"]("summary.txt", "content", False) == expected


def test_registered_list_files_tool_calls_service_layer(monkeypatch: pytest.MonkeyPatch) -> None:
    server = FakeFastMCP()
    filesystem_mcp_server.register_tools(server)
    expected = {"success": True, "data": {"files": []}, "metadata": {}, "error": None}

    def fake_list_files(
        directory: str,
        extension: str | None = None,
        recursive: bool = False,
    ) -> dict[str, Any]:
        assert directory == "resumes"
        assert extension == ".txt"
        assert recursive is True
        return expected

    monkeypatch.setattr(filesystem_mcp_server.fs_tools, "list_files", fake_list_files)

    assert server.tools["list_files"]("resumes", ".txt", True) == expected


def test_registered_search_tool_calls_service_layer(monkeypatch: pytest.MonkeyPatch) -> None:
    server = FakeFastMCP()
    filesystem_mcp_server.register_tools(server)
    expected = {"success": True, "data": {"matches": []}, "metadata": {}, "error": None}

    def fake_search_in_file(filepath: str, keyword: str) -> dict[str, Any]:
        assert filepath == "resume.txt"
        assert keyword == "python"
        return expected

    monkeypatch.setattr(filesystem_mcp_server.fs_tools, "search_in_file", fake_search_in_file)

    assert server.tools["search_in_file"]("resume.txt", "python") == expected


def test_registered_watch_directory_tool_calls_service_layer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = FakeFastMCP()
    filesystem_mcp_server.register_tools(server)
    expected = {"success": True, "data": {"events": []}, "metadata": {}, "error": None}

    def fake_watch_directory(
        directory: str,
        timeout_seconds: float = 1.0,
        recursive: bool = False,
    ) -> dict[str, Any]:
        assert directory == "watch"
        assert timeout_seconds == 0.5
        assert recursive is True
        return expected

    monkeypatch.setattr(
        filesystem_mcp_server.fs_tools,
        "watch_directory",
        fake_watch_directory,
    )

    assert server.tools["watch_directory"]("watch", 0.5, True) == expected


def test_registered_batch_process_tool_calls_service_layer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = FakeFastMCP()
    filesystem_mcp_server.register_tools(server)
    expected = {"success": True, "data": {"results": []}, "metadata": {}, "error": None}

    def fake_batch_process(filepaths: list[str]) -> dict[str, Any]:
        assert filepaths == ["one.txt", "two.txt"]
        return expected

    monkeypatch.setattr(
        filesystem_mcp_server.fs_tools,
        "batch_process",
        fake_batch_process,
    )

    assert server.tools["batch_process"](["one.txt", "two.txt"]) == expected


def test_tool_exceptions_are_converted_to_structured_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = FakeFastMCP()
    filesystem_mcp_server.register_tools(server)

    def broken_read_file(filepath: str) -> dict[str, Any]:
        raise RuntimeError(f"boom: {filepath}")

    monkeypatch.setattr(filesystem_mcp_server.fs_tools, "read_file", broken_read_file)

    response = server.tools["read_file"]("resume.txt")

    assert response["success"] is False
    assert response["data"] is None
    assert response["metadata"]["tool"] == "read_file"
    assert response["error"]["code"] == "MCP_SERVER_ERROR"


def test_run_server_starts_configured_server(monkeypatch: pytest.MonkeyPatch) -> None:
    server = FakeFastMCP()

    monkeypatch.setattr(filesystem_mcp_server, "configure_logging", lambda: None)
    monkeypatch.setattr(filesystem_mcp_server, "create_mcp_server", lambda: server)

    filesystem_mcp_server.run_server()

    assert server.started is True


def test_create_mcp_server_requires_sdk_when_uninstalled() -> None:
    if importlib.util.find_spec("mcp") is not None:
        pytest.skip("MCP SDK is installed; missing-SDK path is not applicable.")

    with pytest.raises(RuntimeError, match="official Python MCP SDK"):
        filesystem_mcp_server.create_mcp_server()
