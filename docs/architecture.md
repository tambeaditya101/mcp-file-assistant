# Architecture

This document describes the architecture for the MCP File Assistant. It is the technical source of truth for module responsibilities, dependency direction, data flow, and architectural boundaries.

## Architectural Goal

The system must allow an AI matching agent to perform filesystem tasks without directly accessing filesystem functions. All file operations must go through MCP:

```text
User -> Matching Agent -> MCP Client -> Filesystem MCP Server -> Filesystem Tools -> Operating System
```

The main architectural rule is:

> The matching agent can decide what should happen, but the MCP server is the only runtime interface to filesystem operations.

## Layers

### 1. User Interaction Layer

The user provides natural language prompts such as:

- "Read all resumes"
- "Find resumes mentioning Python"
- "Create summary for resume_john.pdf"

This layer has no direct filesystem access.

### 2. Matching Agent Layer

Suggested module: `matching_agent.py`

Responsibilities:

- Parse or classify user intent.
- Decide which MCP tool should be called.
- Prepare tool arguments.
- Call the MCP client.
- Interpret structured MCP responses for the user.

Non-responsibilities:

- Reading files directly.
- Importing filesystem tool functions.
- Knowing low-level parsing details for PDF or DOCX.
- Performing OS-level filesystem operations.

The agent should depend only on the MCP client contract.

### 3. MCP Client Layer

Suggested module: `mcp_client.py`

Responsibilities:

- Connect to the MCP server.
- Discover available tools.
- Invoke tools by name.
- Validate request arguments before sending when practical.
- Normalize transport failures into structured client errors.
- Return structured responses to the matching agent.

Non-responsibilities:

- Implementing filesystem behavior.
- Calling filesystem utility functions directly.
- Making agent-level intent decisions.

The MCP client is the only dependency the matching agent uses for file operations.

### 4. MCP Server Layer

Suggested module: `filesystem_mcp_server.py`

Responsibilities:

- Start the official Python MCP SDK server.
- Register all filesystem operations as MCP tools.
- Provide tool discovery.
- Convert MCP tool calls into service-layer calls.
- Convert service responses and exceptions into JSON-RPC-compatible structured responses.
- Apply logging and configuration.

Non-responsibilities:

- Containing parsing or filesystem business logic directly.
- Making matching-agent decisions.
- Returning unstructured strings for operational results.

The server should be thin. It exposes tools; it does not own the domain logic.

### 5. Filesystem Business Logic Layer

Suggested module: `fs_tools.py` or a `tools/` package.

Responsibilities:

- Implement filesystem operations.
- Read TXT, PDF, and DOCX content.
- Write files and create missing directories.
- List files and collect metadata.
- Search file content.
- Watch directories using `watchdog`.
- Batch-process multiple files.
- Raise or return structured domain errors.

Non-responsibilities:

- MCP transport concerns.
- JSON-RPC protocol details.
- Agent prompt interpretation.

This layer should be independently unit-testable.

### 6. Configuration Layer

Suggested module: `config.py`

Responsibilities:

- Load `.env` values.
- Provide typed configuration values.
- Centralize defaults.
- Keep paths, log level, supported extensions, resume directory, and watch directory configurable.

Non-responsibilities:

- Performing filesystem actions.
- Starting the MCP server.
- Owning business rules.

## Dependency Direction

Dependencies should point inward toward stable business logic:

```text
matching_agent.py
  depends on mcp_client.py

mcp_client.py
  depends on MCP SDK client primitives

filesystem_mcp_server.py
  depends on MCP SDK server primitives
  depends on filesystem service layer
  depends on config.py

filesystem service layer
  depends on Python stdlib and file parser libraries
  depends on config.py only for supported defaults when needed

config.py
  depends on environment loading utilities
```

Forbidden dependency examples:

- `matching_agent.py` importing `fs_tools.py`.
- `mcp_client.py` importing `fs_tools.py`.
- Filesystem business logic importing MCP server classes.
- Tool functions reading environment variables directly instead of receiving config or using typed settings.

## Proposed Project Structure

```text
project/
  filesystem_mcp_server.py
  mcp_client.py
  matching_agent.py
  fs_tools.py
  config.py
  requirements.txt
  README.md
  .env.example
  tools/
    __init__.py
  tests/
    test_fs_tools.py
    test_mcp_client.py
    test_mcp_server.py
    test_matching_agent.py
    fixtures/
      resumes/
      documents/
  docs/
    context.md
    architecture.md
    implementation-plan.md
```

If the implementation grows, `fs_tools.py` may be split into a `tools/` package:

```text
tools/
  readers.py
  writers.py
  listing.py
  search.py
  watching.py
  batch.py
  schemas.py
  errors.py
```

This split should happen only when it improves clarity.

## Tool Contracts

All tools should return structured responses. A consistent response shape makes the MCP server, agent, tests, and demos easier to reason about.

Suggested success shape:

```json
{
  "success": true,
  "data": {},
  "metadata": {},
  "error": null
}
```

Suggested failure shape:

```json
{
  "success": false,
  "data": null,
  "metadata": {},
  "error": {
    "code": "INVALID_PATH",
    "message": "The requested file does not exist.",
    "details": {}
  }
}
```

Pydantic models or dataclasses should be used where they improve validation and consistency.

## Filesystem Tool Responsibilities

### `read_file(filepath)`

Responsibilities:

- Validate the path.
- Reject directories.
- Detect unsupported extensions.
- Read `.txt`, `.pdf`, and `.docx`.
- Return extracted content.
- Include metadata such as absolute path, extension, size, and modified time.
- Return structured errors for invalid paths, parse failures, permission errors, and unsupported files.

### `write_file(filepath, content)`

Responsibilities:

- Validate target path.
- Create missing parent directories.
- Write content.
- Support overwrite control.
- Return metadata about the written file.
- Return structured errors for permission failures, invalid paths, and overwrite conflicts.

### `list_files(directory, extension=None)`

Responsibilities:

- Validate the directory.
- Support optional recursion.
- Filter by extension when provided.
- Return each file's name, absolute path, size, modified date, and extension.
- Return structured errors for invalid or inaccessible directories.

### `search_in_file(filepath, keyword)`

Responsibilities:

- Validate path and keyword.
- Read supported file content through the same reader behavior as `read_file`.
- Search case-insensitively.
- Return matching snippets.
- Return line numbers when the source format supports reliable lines, especially TXT.
- Gracefully return structured unsupported-file errors.

### `watch_directory(directory)`

Responsibilities:

- Validate the watched directory.
- Use `watchdog`.
- Detect added, removed, and modified files.
- Return structured event records.
- Avoid blocking forever inside a request unless the tool contract explicitly includes a timeout.

Recommended event shape:

```json
{
  "event_type": "created",
  "path": "/absolute/path/to/file.txt",
  "is_directory": false,
  "timestamp": "2026-07-11T10:00:00Z"
}
```

### `batch_process(filepaths)`

Responsibilities:

- Accept multiple file paths.
- Process each file independently.
- Continue after individual failures.
- Return one structured result per file.
- Include aggregate metadata such as total files, successes, and failures.

## Error Strategy

Use stable error codes so the agent and tests can make reliable decisions.

Recommended codes:

- `INVALID_PATH`
- `PATH_NOT_FOUND`
- `NOT_A_FILE`
- `NOT_A_DIRECTORY`
- `UNSUPPORTED_EXTENSION`
- `PERMISSION_DENIED`
- `PARSE_ERROR`
- `WRITE_CONFLICT`
- `EMPTY_KEYWORD`
- `WATCH_ERROR`
- `MCP_CLIENT_ERROR`
- `MCP_SERVER_ERROR`
- `UNKNOWN_ERROR`

Low-level exceptions should be logged with useful context, then converted into structured errors at the module boundary.

## Configuration

Configuration should be loaded from `.env` through `config.py`.

Recommended keys:

```text
RESUME_DIRECTORY=./data/resumes
WATCH_DIRECTORY=./data/watch
LOG_LEVEL=INFO
SUPPORTED_EXTENSIONS=.txt,.pdf,.docx
MCP_SERVER_NAME=filesystem-assistant
```

No operational path should be hardcoded into the agent, client, or server.

## Logging

Logging should be consistent across layers:

- Server startup and shutdown.
- Tool registration.
- Tool invocation start and completion.
- Structured errors with operation name and path.
- Watch events.
- Batch processing summary.

Avoid logging sensitive file content unless explicitly needed for debugging.

## Testing Architecture

Filesystem business logic should have the deepest unit coverage because it is independently testable.

Recommended coverage:

- TXT, PDF, and DOCX reads.
- Invalid paths.
- Unsupported file extensions.
- Write success and overwrite conflict.
- Directory listing with and without filters.
- Search matches and no matches.
- Watch event behavior using temporary directories.
- Batch processing with mixed success and failure inputs.
- MCP server tool registration and response conversion.
- MCP client discovery and invocation handling.
- Matching agent ensuring calls route through the MCP client only.

