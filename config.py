"""Application configuration.

This module keeps environment loading separate from filesystem business logic.
It intentionally does not perform filesystem operations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path


def _load_dotenv(path: Path = Path(".env")) -> None:
    """Load a small .env file without making python-dotenv mandatory at import."""
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _split_extensions(value: str) -> tuple[str, ...]:
    extensions: list[str] = []
    for item in value.split(","):
        extension = item.strip().lower()
        if not extension:
            continue
        extensions.append(extension if extension.startswith(".") else f".{extension}")
    return tuple(extensions)


@dataclass(frozen=True)
class Settings:
    """Typed application settings loaded from environment variables."""

    resume_directory: Path = Path("./data/resumes")
    watch_directory: Path = Path("./data/watch")
    log_level: str = "INFO"
    supported_extensions: tuple[str, ...] = field(
        default_factory=lambda: (".txt", ".pdf", ".docx")
    )
    mcp_server_name: str = "filesystem-assistant"


def get_settings() -> Settings:
    """Return application settings from .env and process environment."""
    _load_dotenv()

    return Settings(
        resume_directory=Path(os.getenv("RESUME_DIRECTORY", "./data/resumes")),
        watch_directory=Path(os.getenv("WATCH_DIRECTORY", "./data/watch")),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        supported_extensions=_split_extensions(
            os.getenv("SUPPORTED_EXTENSIONS", ".txt,.pdf,.docx")
        ),
        mcp_server_name=os.getenv("MCP_SERVER_NAME", "filesystem-assistant"),
    )
