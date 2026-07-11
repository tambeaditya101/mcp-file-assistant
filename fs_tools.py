"""Filesystem business logic for the MCP File Assistant.

This module is deliberately independent from MCP. The MCP server can expose
these functions later, but the functions do not import or depend on MCP types.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
import logging
from pathlib import Path
import time
from typing import Any

from config import get_settings


logger = logging.getLogger(__name__)


class ErrorCode(StrEnum):
    """Stable error codes shared by filesystem operations."""

    INVALID_PATH = "INVALID_PATH"
    PATH_NOT_FOUND = "PATH_NOT_FOUND"
    NOT_A_FILE = "NOT_A_FILE"
    NOT_A_DIRECTORY = "NOT_A_DIRECTORY"
    UNSUPPORTED_EXTENSION = "UNSUPPORTED_EXTENSION"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    PARSE_ERROR = "PARSE_ERROR"
    WRITE_CONFLICT = "WRITE_CONFLICT"
    EMPTY_KEYWORD = "EMPTY_KEYWORD"
    WATCH_ERROR = "WATCH_ERROR"
    MCP_SERVER_ERROR = "MCP_SERVER_ERROR"
    UNKNOWN_ERROR = "UNKNOWN_ERROR"


@dataclass(frozen=True)
class ToolError:
    """Structured error payload returned by filesystem tools."""

    code: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ToolResponse:
    """Consistent response envelope for filesystem tools."""

    success: bool
    data: Any = None
    metadata: dict[str, Any] = field(default_factory=dict)
    error: ToolError | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        if self.error is None:
            payload["error"] = None
        return payload


def read_file(filepath: str | Path) -> dict[str, Any]:
    """Read TXT, PDF, or DOCX content from a file."""
    if _path_is_blank(filepath):
        return _failure(
            ErrorCode.INVALID_PATH,
            "File path must not be empty.",
            {"path": str(filepath)},
        ).to_dict()

    path = _resolve_path(filepath)
    validation_error = _validate_file(path)
    if validation_error:
        return validation_error.to_dict()

    extension = path.suffix.lower()
    if not _is_supported_extension(extension):
        return _failure(
            ErrorCode.UNSUPPORTED_EXTENSION,
            f"Unsupported file extension: {extension or '<none>'}.",
            {"path": str(path), "extension": extension},
        ).to_dict()

    try:
        content = _read_supported_file(path)
    except PermissionError:
        logger.exception("Permission denied while reading file: %s", path)
        return _failure(
            ErrorCode.PERMISSION_DENIED,
            "Permission denied while reading the file.",
            {"path": str(path)},
        ).to_dict()
    except Exception as exc:  # noqa: BLE001 - boundary converts unknown parser errors
        logger.exception("Failed to parse file: %s", path)
        return _failure(
            ErrorCode.PARSE_ERROR,
            "Failed to parse the file.",
            {"path": str(path), "reason": str(exc)},
        ).to_dict()

    metadata = _file_metadata(path)
    logger.info("Read file successfully: %s", path)
    return _success({"content": content}, metadata).to_dict()


def write_file(
    filepath: str | Path,
    content: str,
    overwrite: bool = True,
) -> dict[str, Any]:
    """Write text content to a file, creating parent directories when needed."""
    if _path_is_blank(filepath):
        return _failure(
            ErrorCode.INVALID_PATH,
            "File path must not be empty.",
            {"path": str(filepath)},
        ).to_dict()

    path = _resolve_path(filepath)
    if path.exists() and path.is_dir():
        return _failure(
            ErrorCode.NOT_A_FILE,
            "The target path is a directory.",
            {"path": str(path)},
        ).to_dict()

    if path.exists() and not overwrite:
        return _failure(
            ErrorCode.WRITE_CONFLICT,
            "The target file already exists and overwrite is disabled.",
            {"path": str(path)},
        ).to_dict()

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    except PermissionError:
        logger.exception("Permission denied while writing file: %s", path)
        return _failure(
            ErrorCode.PERMISSION_DENIED,
            "Permission denied while writing the file.",
            {"path": str(path)},
        ).to_dict()
    except OSError as exc:
        logger.exception("Failed to write file: %s", path)
        return _failure(
            ErrorCode.INVALID_PATH,
            "Failed to write the file.",
            {"path": str(path), "reason": str(exc)},
        ).to_dict()

    logger.info("Wrote file successfully: %s", path)
    return _success({"written": True}, _file_metadata(path)).to_dict()


def list_files(
    directory: str | Path,
    extension: str | None = None,
    recursive: bool = False,
) -> dict[str, Any]:
    """List files in a directory with metadata and optional extension filtering."""
    if _path_is_blank(directory):
        return _failure(
            ErrorCode.INVALID_PATH,
            "Directory path must not be empty.",
            {"path": str(directory)},
        ).to_dict()

    path = _resolve_path(directory)
    validation_error = _validate_directory(path)
    if validation_error:
        return validation_error.to_dict()

    normalized_extension = _normalize_extension(extension)
    pattern = "**/*" if recursive else "*"

    try:
        files = [
            _file_listing_metadata(item)
            for item in sorted(path.glob(pattern))
            if item.is_file()
            and (
                normalized_extension is None
                or item.suffix.lower() == normalized_extension
            )
        ]
    except PermissionError:
        logger.exception("Permission denied while listing directory: %s", path)
        return _failure(
            ErrorCode.PERMISSION_DENIED,
            "Permission denied while listing the directory.",
            {"path": str(path)},
        ).to_dict()

    metadata = {
        "directory": str(path),
        "count": len(files),
        "recursive": recursive,
        "extension": normalized_extension,
    }
    logger.info("Listed %s files in directory: %s", len(files), path)
    return _success({"files": files}, metadata).to_dict()


def search_in_file(filepath: str | Path, keyword: str) -> dict[str, Any]:
    """Search for a keyword in a supported file."""
    if not keyword or not keyword.strip():
        return _failure(
            ErrorCode.EMPTY_KEYWORD,
            "Search keyword must not be empty.",
        ).to_dict()

    read_response = read_file(filepath)
    if not read_response["success"]:
        return read_response

    content = read_response["data"]["content"]
    lowered_keyword = keyword.lower()
    matches = _find_matches(content, lowered_keyword)

    metadata = {
        **read_response["metadata"],
        "keyword": keyword,
        "match_count": len(matches),
    }
    logger.info("Found %s matches in file: %s", len(matches), filepath)
    return _success({"matches": matches}, metadata).to_dict()


def watch_directory(
    directory: str | Path,
    timeout_seconds: float = 1.0,
    recursive: bool = False,
) -> dict[str, Any]:
    """Watch a directory for created, modified, and deleted filesystem events."""
    if _path_is_blank(directory):
        return _failure(
            ErrorCode.INVALID_PATH,
            "Directory path must not be empty.",
            {"path": str(directory)},
        ).to_dict()

    path = _resolve_path(directory)
    validation_error = _validate_directory(path)
    if validation_error:
        return validation_error.to_dict()

    if timeout_seconds <= 0:
        return _failure(
            ErrorCode.WATCH_ERROR,
            "Watch timeout must be greater than zero.",
            {"timeout_seconds": timeout_seconds},
        ).to_dict()

    try:
        events = _collect_watchdog_events(path, timeout_seconds, recursive)
    except ImportError:
        logger.exception("watchdog is required to watch directories")
        return _failure(
            ErrorCode.WATCH_ERROR,
            "watchdog is required to watch directories.",
            {"dependency": "watchdog"},
        ).to_dict()
    except Exception as exc:  # noqa: BLE001 - boundary converts watcher errors
        logger.exception("Failed to watch directory: %s", path)
        return _failure(
            ErrorCode.WATCH_ERROR,
            "Failed to watch the directory.",
            {"path": str(path), "reason": str(exc)},
        ).to_dict()

    metadata = {
        "directory": str(path),
        "event_count": len(events),
        "recursive": recursive,
        "timeout_seconds": timeout_seconds,
    }
    logger.info("Watched directory %s and captured %s events", path, len(events))
    return _success({"events": events}, metadata).to_dict()


def batch_process(filepaths: list[str | Path] | tuple[str | Path, ...]) -> dict[str, Any]:
    """Read multiple files and return one structured result per file."""
    if not filepaths:
        return _failure(
            ErrorCode.INVALID_PATH,
            "At least one file path is required for batch processing.",
            {"file_count": 0},
        ).to_dict()

    results: list[dict[str, Any]] = []
    for filepath in filepaths:
        response = read_file(filepath)
        results.append(
            {
                "filepath": str(filepath),
                "success": response["success"],
                "response": response,
            }
        )

    successes = sum(1 for result in results if result["success"])
    failures = len(results) - successes
    metadata = {
        "total_files": len(results),
        "successes": successes,
        "failures": failures,
    }
    logger.info(
        "Batch processed %s files: %s successes, %s failures",
        len(results),
        successes,
        failures,
    )
    return _success({"results": results}, metadata).to_dict()


def _success(data: Any, metadata: dict[str, Any] | None = None) -> ToolResponse:
    return ToolResponse(success=True, data=data, metadata=metadata or {})


def _failure(
    code: ErrorCode,
    message: str,
    details: dict[str, Any] | None = None,
) -> ToolResponse:
    return ToolResponse(
        success=False,
        metadata={},
        error=ToolError(code=code.value, message=message, details=details or {}),
    )


def _resolve_path(filepath: str | Path) -> Path:
    return Path(filepath).expanduser().resolve()


def _path_is_blank(filepath: str | Path) -> bool:
    return isinstance(filepath, str) and not filepath.strip()


def _validate_file(path: Path) -> ToolResponse | None:
    if not path.exists():
        return _failure(
            ErrorCode.PATH_NOT_FOUND,
            "The requested file does not exist.",
            {"path": str(path)},
        )
    if not path.is_file():
        return _failure(
            ErrorCode.NOT_A_FILE,
            "The requested path is not a file.",
            {"path": str(path)},
        )
    return None


def _validate_directory(path: Path) -> ToolResponse | None:
    if not path.exists():
        return _failure(
            ErrorCode.PATH_NOT_FOUND,
            "The requested directory does not exist.",
            {"path": str(path)},
        )
    if not path.is_dir():
        return _failure(
            ErrorCode.NOT_A_DIRECTORY,
            "The requested path is not a directory.",
            {"path": str(path)},
        )
    return None


def _is_supported_extension(extension: str) -> bool:
    return extension.lower() in get_settings().supported_extensions


def _read_supported_file(path: Path) -> str:
    extension = path.suffix.lower()
    if extension == ".txt":
        return path.read_text(encoding="utf-8")
    if extension == ".pdf":
        return _read_pdf(path)
    if extension == ".docx":
        return _read_docx(path)
    raise ValueError(f"Unsupported file extension: {extension}")


def _read_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("pypdf is required to read PDF files.") from exc

    reader = PdfReader(str(path))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _read_docx(path: Path) -> str:
    try:
        from docx import Document
    except ImportError as exc:
        raise RuntimeError("python-docx is required to read DOCX files.") from exc

    document = Document(str(path))
    return "\n".join(paragraph.text for paragraph in document.paragraphs)


def _file_metadata(path: Path) -> dict[str, Any]:
    stat = path.stat()
    return {
        "filename": path.name,
        "absolute_path": str(path),
        "size": stat.st_size,
        "modified_date": _format_timestamp(stat.st_mtime),
        "extension": path.suffix.lower(),
    }


def _file_listing_metadata(path: Path) -> dict[str, Any]:
    return _file_metadata(path)


def _format_timestamp(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()


def _normalize_extension(extension: str | None) -> str | None:
    if extension is None:
        return None
    cleaned = extension.strip().lower()
    if not cleaned:
        return None
    return cleaned if cleaned.startswith(".") else f".{cleaned}"


def _find_matches(content: str, lowered_keyword: str) -> list[dict[str, Any]]:
    matches: list[dict[str, Any]] = []
    for line_number, line in enumerate(content.splitlines(), start=1):
        lowered_line = line.lower()
        if lowered_keyword not in lowered_line:
            continue
        matches.append(
            {
                "line_number": line_number,
                "snippet": _build_snippet(line, lowered_line.index(lowered_keyword)),
            }
        )
    return matches


def _build_snippet(line: str, start_index: int, context_chars: int = 40) -> str:
    start = max(start_index - context_chars, 0)
    end = min(start_index + context_chars, len(line))
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(line) else ""
    return f"{prefix}{line[start:end]}{suffix}"


def _collect_watchdog_events(
    directory: Path,
    timeout_seconds: float,
    recursive: bool,
) -> list[dict[str, Any]]:
    from watchdog.events import FileSystemEvent, FileSystemEventHandler
    from watchdog.observers import Observer

    events: list[dict[str, Any]] = []

    class DirectoryEventHandler(FileSystemEventHandler):
        def on_created(self, event: FileSystemEvent) -> None:
            events.append(_watch_event("created", event))

        def on_modified(self, event: FileSystemEvent) -> None:
            events.append(_watch_event("modified", event))

        def on_deleted(self, event: FileSystemEvent) -> None:
            events.append(_watch_event("removed", event))

    observer = Observer()
    observer.schedule(DirectoryEventHandler(), str(directory), recursive=recursive)
    observer.start()
    try:
        time.sleep(timeout_seconds)
    finally:
        observer.stop()
        observer.join()

    return events


def _watch_event(event_type: str, event: Any) -> dict[str, Any]:
    return {
        "event_type": event_type,
        "path": str(Path(event.src_path).expanduser().resolve()),
        "is_directory": bool(event.is_directory),
        "timestamp": _format_timestamp(time.time()),
    }
