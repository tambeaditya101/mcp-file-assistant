# MCP File Assistant

An AI-powered file assistant built with Python 3.11+ and the official Python Model Context Protocol (MCP) SDK.

The key boundary is intentional: the matching agent never calls filesystem functions directly. User prompts are handled by the matching agent, routed through the MCP client, exposed by the MCP server, and then executed by filesystem business logic.

```text
User -> Matching Agent -> MCP Client -> Filesystem MCP Server -> Filesystem Tools -> Operating System
```

## Status

Phases 1 through 9 are implemented:

- Project structure and documentation split.
- Filesystem business logic.
- MCP server tool exposure.
- MCP client wrapper.
- Deterministic matching agent.
- Directory watching.
- Batch processing.
- Tests, examples, and demo script.
- Final README usage documentation.

## Project Structure

```text
.
  config.py
  demo.py
  filesystem_mcp_server.py
  fs_tools.py
  matching_agent.py
  mcp_client.py
  requirements.txt
  pytest.ini
  .env.example
  data/
    resumes/
    watch/
  docs/
    architecture.md
    context.md
    implementation-plan.md
  examples/
    documents/
    prompts.txt
    resumes/
  tests/
    fixtures/
      documents/
      resumes/
  tools/
```

## Setup

Create and activate a virtual environment:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Create local configuration:

```bash
cp .env.example .env
```

## Environment Variables

Configuration is loaded by [config.py](config.py) from `.env` and environment variables.

```text
RESUME_DIRECTORY=./data/resumes
WATCH_DIRECTORY=./data/watch
LOG_LEVEL=INFO
SUPPORTED_EXTENSIONS=.txt,.pdf,.docx
MCP_SERVER_NAME=filesystem-assistant
```

- `RESUME_DIRECTORY`: default directory used by the matching agent for resume prompts.
- `WATCH_DIRECTORY`: default directory reserved for watch workflows.
- `LOG_LEVEL`: Python logging level, such as `INFO` or `DEBUG`.
- `SUPPORTED_EXTENSIONS`: comma-separated file extensions supported by readers.
- `MCP_SERVER_NAME`: name passed to the MCP server.

## Run The Demo

The demo runs without the MCP SDK by using an in-memory FastMCP-compatible registry and MCP-client-like session. The matching agent still communicates through the MCP client wrapper.

```bash
python3 demo.py
```

Example prompts are stored in [examples/prompts.txt](examples/prompts.txt):

```text
Read all resumes
Find resumes mentioning Python
Create summary for resume_john.txt
```

## Start The MCP Server

After installing dependencies, start the filesystem MCP server:

```bash
python3 filesystem_mcp_server.py
```

The server registers all filesystem capabilities as MCP tools. The server layer is intentionally thin; file parsing and filesystem rules remain in [fs_tools.py](fs_tools.py).

## Use The Matching Agent

The matching agent is implemented in [matching_agent.py](matching_agent.py). It supports these deterministic prompt families:

- `Read all resumes`
- `Find resumes mentioning Python`
- `Create summary for resume_john.txt`

The agent accepts any object that follows the MCP client contract: an async `invoke_tool(tool_name, arguments)` method. In normal use, pass `MCPFileAssistantClient` from [mcp_client.py](mcp_client.py).

Minimal example:

```python
import asyncio

from matching_agent import MatchingAgent
from mcp_client import stdio_file_assistant_client


async def main() -> None:
    async with stdio_file_assistant_client() as client:
        agent = MatchingAgent(client)
        response = await agent.handle_prompt("Find resumes mentioning Python")
        print(response)


asyncio.run(main())
```

## MCP Tools

All tools return a structured envelope:

```json
{
  "success": true,
  "data": {},
  "metadata": {},
  "error": null
}
```

On failure:

```json
{
  "success": false,
  "data": null,
  "metadata": {},
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable message.",
    "details": {}
  }
}
```

### `read_file`

Reads TXT, PDF, or DOCX content.

```json
{
  "filepath": "examples/resumes/resume_john.txt"
}
```

### `write_file`

Writes text content and creates missing parent directories.

```json
{
  "filepath": "data/resumes/resume_john_summary.txt",
  "content": "Resume Summary\n\nPython developer...",
  "overwrite": true
}
```

### `list_files`

Lists files with metadata. Supports optional extension filtering and recursion.

```json
{
  "directory": "examples/resumes",
  "extension": ".txt",
  "recursive": true
}
```

### `search_in_file`

Searches a supported file case-insensitively.

```json
{
  "filepath": "examples/resumes/resume_john.txt",
  "keyword": "Python"
}
```

### `watch_directory`

Watches a directory for a bounded time window and returns created, modified, and removed events.

```json
{
  "directory": "data/watch",
  "timeout_seconds": 1.0,
  "recursive": false
}
```

### `batch_process`

Processes multiple files and returns one structured result per file while continuing after failures.

```json
{
  "filepaths": [
    "examples/resumes/resume_john.txt",
    "examples/resumes/resume_jane.txt",
    "examples/documents/notes.md"
  ]
}
```

## Tests

Run the complete deterministic test suite:

```bash
python3 -m pytest
```

Run targeted suites:

```bash
python3 -m pytest tests/test_fs_tools.py
python3 -m pytest tests/test_mcp_server.py
python3 -m pytest tests/test_mcp_client.py
python3 -m pytest tests/test_matching_agent.py
python3 -m pytest tests/test_integration.py
python3 -m pytest tests/test_demo.py
```

Compile-check the project:

```bash
python3 -m compileall .
```

Some tests are dependency-gated and skip automatically when optional runtime dependencies are not installed:

- PDF reader test requires `pypdf`.
- DOCX reader test requires `python-docx`.
- Live directory watch test requires `watchdog`.

No formatter or linter is configured yet.

## Documentation

- [docs/context.md](docs/context.md): project brief and requirements.
- [docs/architecture.md](docs/architecture.md): architecture, boundaries, contracts, errors, config, logging, and testing strategy.
- [docs/implementation-plan.md](docs/implementation-plan.md): phase-wise implementation plan.

