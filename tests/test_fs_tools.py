from pathlib import Path

import pytest

from fs_tools import (
    batch_process,
    ErrorCode,
    list_files,
    read_file,
    search_in_file,
    watch_directory,
    write_file,
)


def test_read_file_reads_txt_with_metadata(tmp_path: Path) -> None:
    target = tmp_path / "resume.txt"
    target.write_text("Python developer\nMCP experience", encoding="utf-8")

    response = read_file(target)

    assert response["success"] is True
    assert response["data"]["content"] == "Python developer\nMCP experience"
    assert response["metadata"]["filename"] == "resume.txt"
    assert response["metadata"]["extension"] == ".txt"
    assert response["error"] is None


def test_read_file_handles_missing_path(tmp_path: Path) -> None:
    response = read_file(tmp_path / "missing.txt")

    assert response["success"] is False
    assert response["error"]["code"] == ErrorCode.PATH_NOT_FOUND


def test_read_file_rejects_blank_path() -> None:
    response = read_file(" ")

    assert response["success"] is False
    assert response["error"]["code"] == ErrorCode.INVALID_PATH


def test_read_file_rejects_unsupported_extension(tmp_path: Path) -> None:
    target = tmp_path / "resume.md"
    target.write_text("# Resume", encoding="utf-8")

    response = read_file(target)

    assert response["success"] is False
    assert response["error"]["code"] == ErrorCode.UNSUPPORTED_EXTENSION


def test_read_file_supports_pdf_when_dependency_is_available(tmp_path: Path) -> None:
    pypdf = pytest.importorskip("pypdf")
    target = tmp_path / "blank.pdf"
    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=72, height=72)
    with target.open("wb") as file:
        writer.write(file)

    response = read_file(target)

    assert response["success"] is True
    assert response["metadata"]["extension"] == ".pdf"
    assert "content" in response["data"]


def test_read_file_supports_docx_when_dependency_is_available(tmp_path: Path) -> None:
    docx = pytest.importorskip("docx")
    target = tmp_path / "resume.docx"
    document = docx.Document()
    document.add_paragraph("Python developer with MCP experience")
    document.save(target)

    response = read_file(target)

    assert response["success"] is True
    assert response["metadata"]["extension"] == ".docx"
    assert "Python developer" in response["data"]["content"]


def test_write_file_creates_missing_directories(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "summary.txt"

    response = write_file(target, "Summary content")

    assert response["success"] is True
    assert target.read_text(encoding="utf-8") == "Summary content"
    assert response["metadata"]["filename"] == "summary.txt"


def test_write_file_respects_overwrite_false(tmp_path: Path) -> None:
    target = tmp_path / "summary.txt"
    target.write_text("existing", encoding="utf-8")

    response = write_file(target, "new", overwrite=False)

    assert response["success"] is False
    assert response["error"]["code"] == ErrorCode.WRITE_CONFLICT
    assert target.read_text(encoding="utf-8") == "existing"


def test_list_files_filters_by_extension(tmp_path: Path) -> None:
    (tmp_path / "one.txt").write_text("one", encoding="utf-8")
    (tmp_path / "two.pdf").write_text("two", encoding="utf-8")
    (tmp_path / "nested").mkdir()
    (tmp_path / "nested" / "three.txt").write_text("three", encoding="utf-8")

    response = list_files(tmp_path, extension="txt", recursive=True)

    assert response["success"] is True
    filenames = {item["filename"] for item in response["data"]["files"]}
    assert filenames == {"one.txt", "three.txt"}
    assert response["metadata"]["count"] == 2


def test_list_files_handles_non_directory(tmp_path: Path) -> None:
    target = tmp_path / "file.txt"
    target.write_text("content", encoding="utf-8")

    response = list_files(target)

    assert response["success"] is False
    assert response["error"]["code"] == ErrorCode.NOT_A_DIRECTORY


def test_list_files_rejects_blank_directory() -> None:
    response = list_files("")

    assert response["success"] is False
    assert response["error"]["code"] == ErrorCode.INVALID_PATH


def test_search_in_file_returns_case_insensitive_matches(tmp_path: Path) -> None:
    target = tmp_path / "resume.txt"
    target.write_text(
        "Python developer\nJava developer\npython automation",
        encoding="utf-8",
    )

    response = search_in_file(target, "PYTHON")

    assert response["success"] is True
    assert response["metadata"]["match_count"] == 2
    assert [match["line_number"] for match in response["data"]["matches"]] == [1, 3]


def test_search_in_file_rejects_empty_keyword(tmp_path: Path) -> None:
    target = tmp_path / "resume.txt"
    target.write_text("Python developer", encoding="utf-8")

    response = search_in_file(target, " ")

    assert response["success"] is False
    assert response["error"]["code"] == ErrorCode.EMPTY_KEYWORD


def test_watch_directory_handles_invalid_directory(tmp_path: Path) -> None:
    response = watch_directory(tmp_path / "missing")

    assert response["success"] is False
    assert response["error"]["code"] == ErrorCode.PATH_NOT_FOUND


def test_watch_directory_rejects_invalid_timeout(tmp_path: Path) -> None:
    response = watch_directory(tmp_path, timeout_seconds=0)

    assert response["success"] is False
    assert response["error"]["code"] == ErrorCode.WATCH_ERROR


def test_watch_directory_detects_created_modified_deleted_events(tmp_path: Path) -> None:
    pytest.importorskip("watchdog")
    import threading
    import time

    target = tmp_path / "watched.txt"
    result: dict[str, object] = {}

    def watch() -> None:
        result["response"] = watch_directory(tmp_path, timeout_seconds=0.6)

    thread = threading.Thread(target=watch)
    thread.start()
    time.sleep(0.1)
    target.write_text("created", encoding="utf-8")
    time.sleep(0.1)
    target.write_text("modified", encoding="utf-8")
    time.sleep(0.1)
    target.unlink()
    thread.join(timeout=2)

    response = result["response"]
    assert isinstance(response, dict)
    assert response["success"] is True
    event_types = {event["event_type"] for event in response["data"]["events"]}
    assert {"created", "modified", "removed"}.issubset(event_types)


def test_batch_process_handles_all_success(tmp_path: Path) -> None:
    first = tmp_path / "first.txt"
    second = tmp_path / "second.txt"
    first.write_text("first", encoding="utf-8")
    second.write_text("second", encoding="utf-8")

    response = batch_process([first, second])

    assert response["success"] is True
    assert response["metadata"] == {
        "total_files": 2,
        "successes": 2,
        "failures": 0,
    }
    assert [item["success"] for item in response["data"]["results"]] == [True, True]


def test_batch_process_continues_after_failures(tmp_path: Path) -> None:
    valid = tmp_path / "valid.txt"
    unsupported = tmp_path / "unsupported.md"
    missing = tmp_path / "missing.txt"
    valid.write_text("valid", encoding="utf-8")
    unsupported.write_text("# unsupported", encoding="utf-8")

    response = batch_process([valid, unsupported, missing])

    assert response["success"] is True
    assert response["metadata"]["total_files"] == 3
    assert response["metadata"]["successes"] == 1
    assert response["metadata"]["failures"] == 2
    errors = [
        item["response"]["error"]["code"]
        for item in response["data"]["results"]
        if not item["success"]
    ]
    assert errors == [ErrorCode.UNSUPPORTED_EXTENSION, ErrorCode.PATH_NOT_FOUND]


def test_batch_process_handles_all_failures(tmp_path: Path) -> None:
    missing_one = tmp_path / "missing-one.txt"
    missing_two = tmp_path / "missing-two.txt"

    response = batch_process([missing_one, missing_two])

    assert response["success"] is True
    assert response["metadata"]["successes"] == 0
    assert response["metadata"]["failures"] == 2
    assert all(not item["success"] for item in response["data"]["results"])


def test_batch_process_rejects_empty_input() -> None:
    response = batch_process([])

    assert response["success"] is False
    assert response["error"]["code"] == ErrorCode.INVALID_PATH
