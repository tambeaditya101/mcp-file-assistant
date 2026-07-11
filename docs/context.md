# Project Context

This project builds an AI-powered File Assistant from scratch using Python 3.11+ and the official Python Model Context Protocol (MCP) SDK.

The assistant exposes filesystem capabilities through an MCP server. The matching agent must communicate with the filesystem only through an MCP client. It must never call filesystem functions directly.

## Objective

Create a production-quality MCP-based file assistant that can read, write, list, search, watch, and batch-process files while preserving a clean separation between agent behavior, MCP transport, and filesystem business logic.

## Core Flow

```text
User
  |
  v
Matching Agent
  |
  v
MCP Client
  |
  v
Filesystem MCP Server
  |
  v
Filesystem Tools
  |
  v
Operating System
```

The MCP server is the single interface for filesystem operations.

## Required Capabilities

The project must implement these filesystem operations:

- `read_file(filepath)`: read TXT, PDF, and DOCX files with metadata and structured errors.
- `write_file(filepath, content)`: create missing directories when needed and support controlled overwrites.
- `list_files(directory, extension=None)`: list files with optional recursion and extension filtering.
- `search_in_file(filepath, keyword)`: case-insensitive content search with snippets and line numbers where available.
- `watch_directory(directory)`: monitor added, removed, and modified files using `watchdog`.
- `batch_process(filepaths)`: process multiple files and return one result per file while continuing after failures.

## Required Application Parts

- Filesystem business logic independent from MCP.
- MCP server exposing every filesystem capability as tools.
- MCP client responsible for server connection, tool discovery, invocation, and failure handling.
- Matching agent that selects MCP tools from user prompts such as:
  - "Read all resumes"
  - "Find resumes mentioning Python"
  - "Create summary for resume_john.pdf"
- Configuration using `.env` and `config.py`.
- Tests, examples, demo script, and user-facing documentation.

## Documentation Map

- [architecture.md](architecture.md): detailed system architecture, module responsibilities, boundaries, and data contracts.
- [implementation-plan.md](implementation-plan.md): phase-wise implementation plan with deliverables and test focus.

## Constraints

- Do not assume any previous codebase exists.
- Do not search for or expect old milestone files such as `fs_tools.py` or `llm_file_assistant.py`.
- Build incrementally from a clean project.
- Keep business logic reusable and independent from MCP transport.
- Use type hints, structured responses, structured errors, logging, and focused functions.
- Follow SOLID principles, especially the Single Responsibility Principle.

