"""Deterministic matching agent for filesystem prompts.

The agent interprets user prompts and invokes filesystem tools only through an
MCP client. It must not import or call filesystem business logic directly.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import logging
from pathlib import Path
import re
from typing import Any, Protocol

from config import get_settings


logger = logging.getLogger(__name__)

AGENT_ERROR = "AGENT_ERROR"
SUPPORTED_RESUME_EXTENSIONS = (".txt", ".pdf", ".docx")


class ToolInvoker(Protocol):
    """Minimal MCP client protocol required by the agent."""

    async def invoke_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        ...


@dataclass(frozen=True)
class AgentPlan:
    """A deterministic plan selected from a user prompt."""

    intent: str
    steps: list[dict[str, Any]]
    parameters: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class MatchingAgent:
    """User-facing agent that routes filesystem work through an MCP client."""

    def __init__(
        self,
        mcp_client: ToolInvoker,
        resume_directory: str | Path | None = None,
    ) -> None:
        self._mcp_client = mcp_client
        settings = get_settings()
        self._resume_directory = Path(resume_directory or settings.resume_directory)

    def plan_prompt(self, prompt: str) -> dict[str, Any]:
        """Return the deterministic MCP tool plan for a prompt."""
        plan = self._build_plan(prompt)
        if isinstance(plan, AgentPlan):
            return {
                "success": True,
                "data": {"plan": plan.to_dict()},
                "metadata": {"intent": plan.intent},
                "error": None,
            }
        return plan

    async def handle_prompt(self, prompt: str) -> dict[str, Any]:
        """Interpret a prompt and execute the required MCP tool calls."""
        plan_or_error = self._build_plan(prompt)
        if not isinstance(plan_or_error, AgentPlan):
            return plan_or_error

        logger.info("Handling prompt with intent: %s", plan_or_error.intent)
        if plan_or_error.intent == "read_all_resumes":
            return await self._read_all_resumes(plan_or_error)
        if plan_or_error.intent == "find_resumes_by_keyword":
            return await self._find_resumes_by_keyword(plan_or_error)
        if plan_or_error.intent == "create_resume_summary":
            return await self._create_resume_summary(plan_or_error)

        return _agent_error(
            "Unsupported prompt intent.",
            {"intent": plan_or_error.intent, "prompt": prompt},
        )

    def _build_plan(self, prompt: str) -> AgentPlan | dict[str, Any]:
        normalized = _normalize_prompt(prompt)
        if not normalized:
            return _agent_error("Prompt must not be empty.")

        if _is_read_all_resumes_prompt(normalized):
            directory = str(self._resume_directory)
            return AgentPlan(
                intent="read_all_resumes",
                steps=[
                    {
                        "tool": "list_files",
                        "arguments": {"directory": directory, "recursive": True},
                    },
                    {
                        "tool": "read_file",
                        "arguments": {"filepath": "<each supported resume file>"},
                    },
                ],
                parameters={"directory": directory},
            )

        keyword = _extract_find_keyword(normalized)
        if keyword:
            directory = str(self._resume_directory)
            return AgentPlan(
                intent="find_resumes_by_keyword",
                steps=[
                    {
                        "tool": "list_files",
                        "arguments": {"directory": directory, "recursive": True},
                    },
                    {
                        "tool": "search_in_file",
                        "arguments": {
                            "filepath": "<each supported resume file>",
                            "keyword": keyword,
                        },
                    },
                ],
                parameters={"directory": directory, "keyword": keyword},
            )

        summary_file = _extract_summary_filename(normalized)
        if summary_file:
            source_path = self._resume_directory / summary_file
            output_path = source_path.with_name(f"{source_path.stem}_summary.txt")
            return AgentPlan(
                intent="create_resume_summary",
                steps=[
                    {
                        "tool": "read_file",
                        "arguments": {"filepath": str(source_path)},
                    },
                    {
                        "tool": "write_file",
                        "arguments": {
                            "filepath": str(output_path),
                            "content": "<generated summary>",
                            "overwrite": True,
                        },
                    },
                ],
                parameters={
                    "source_path": str(source_path),
                    "output_path": str(output_path),
                },
            )

        return _agent_error(
            "Unsupported prompt. Try reading resumes, finding resumes by keyword, "
            "or creating a resume summary.",
            {"prompt": prompt},
        )

    async def _read_all_resumes(self, plan: AgentPlan) -> dict[str, Any]:
        listed = await self._mcp_client.invoke_tool(
            "list_files",
            {"directory": plan.parameters["directory"], "recursive": True},
        )
        if not listed["success"]:
            return listed

        files = _supported_files_from_listing(listed)
        reads = []
        for file_info in files:
            response = await self._mcp_client.invoke_tool(
                "read_file",
                {"filepath": file_info["absolute_path"]},
            )
            reads.append(
                {
                    "file": file_info,
                    "response": response,
                }
            )

        successes = [item for item in reads if item["response"]["success"]]
        return _agent_success(
            {"files": reads},
            {
                "intent": plan.intent,
                "total_files": len(reads),
                "successes": len(successes),
                "failures": len(reads) - len(successes),
            },
        )

    async def _find_resumes_by_keyword(self, plan: AgentPlan) -> dict[str, Any]:
        keyword = plan.parameters["keyword"]
        listed = await self._mcp_client.invoke_tool(
            "list_files",
            {"directory": plan.parameters["directory"], "recursive": True},
        )
        if not listed["success"]:
            return listed

        results = []
        matched = []
        for file_info in _supported_files_from_listing(listed):
            response = await self._mcp_client.invoke_tool(
                "search_in_file",
                {"filepath": file_info["absolute_path"], "keyword": keyword},
            )
            item = {"file": file_info, "response": response}
            results.append(item)
            if response["success"] and response["metadata"].get("match_count", 0) > 0:
                matched.append(item)

        return _agent_success(
            {"matches": matched, "results": results},
            {
                "intent": plan.intent,
                "keyword": keyword,
                "searched_files": len(results),
                "matched_files": len(matched),
            },
        )

    async def _create_resume_summary(self, plan: AgentPlan) -> dict[str, Any]:
        source_path = plan.parameters["source_path"]
        output_path = plan.parameters["output_path"]

        read_response = await self._mcp_client.invoke_tool(
            "read_file",
            {"filepath": source_path},
        )
        if not read_response["success"]:
            return read_response

        content = read_response["data"].get("content", "")
        summary = _create_simple_summary(content)
        write_response = await self._mcp_client.invoke_tool(
            "write_file",
            {
                "filepath": output_path,
                "content": summary,
                "overwrite": True,
            },
        )
        if not write_response["success"]:
            return write_response

        return _agent_success(
            {
                "source_path": source_path,
                "summary_path": output_path,
                "summary": summary,
                "write_response": write_response,
            },
            {"intent": plan.intent},
        )


def _normalize_prompt(prompt: str) -> str:
    return " ".join(prompt.strip().lower().split())


def _is_read_all_resumes_prompt(normalized: str) -> bool:
    return "read" in normalized and "resume" in normalized and "all" in normalized


def _extract_find_keyword(normalized: str) -> str | None:
    if "resume" not in normalized:
        return None

    patterns = [
        r"\bmentioning\s+([a-z0-9_+#.\-]+)",
        r"\bmentions?\s+([a-z0-9_+#.\-]+)",
        r"\bwith\s+([a-z0-9_+#.\-]+)",
        r"\bfind\s+resumes?\s+.*\b([a-z0-9_+#.\-]+)$",
    ]
    for pattern in patterns:
        match = re.search(pattern, normalized)
        if match:
            keyword = match.group(1).strip(" .")
            return keyword or None
    return None


def _extract_summary_filename(normalized: str) -> str | None:
    if "summary" not in normalized and "summar" not in normalized:
        return None

    match = re.search(r"\b([\w.\-]+\.(?:txt|pdf|docx))\b", normalized)
    if not match:
        return None
    return match.group(1)


def _supported_files_from_listing(list_response: dict[str, Any]) -> list[dict[str, Any]]:
    files = list_response.get("data", {}).get("files", [])
    return [
        file_info
        for file_info in files
        if file_info.get("extension", "").lower() in SUPPORTED_RESUME_EXTENSIONS
    ]


def _create_simple_summary(content: str, max_sentences: int = 3) -> str:
    cleaned = " ".join(content.split())
    if not cleaned:
        return "Summary unavailable: the source file did not contain readable text."

    sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    selected = [sentence for sentence in sentences if sentence][:max_sentences]
    return "\n".join(
        [
            "Resume Summary",
            "",
            " ".join(selected),
        ]
    )


def _agent_success(data: Any, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "success": True,
        "data": data,
        "metadata": metadata or {},
        "error": None,
    }


def _agent_error(
    message: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "success": False,
        "data": None,
        "metadata": {},
        "error": {
            "code": AGENT_ERROR,
            "message": message,
            "details": details or {},
        },
    }
