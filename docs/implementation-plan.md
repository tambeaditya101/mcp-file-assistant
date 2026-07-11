# Implementation Plan

This document defines the phase-wise implementation plan for the MCP File Assistant. Each phase should produce a working, reviewable increment.

At the end of every phase, document:

- What was implemented.
- Why it was implemented that way.
- How to test it.

Unless explicitly instructed otherwise, wait for confirmation before moving to the next phase.

## Phase 1: Requirements and Architecture

Goal: establish the project foundation before writing application code.

Deliverables:

- Confirm requirements from [context.md](context.md).
- Finalize architecture from [architecture.md](architecture.md).
- Create the initial folder structure.
- Create `requirements.txt`.
- Create `.env.example`.
- Create a basic `README.md`.

Implementation notes:

- Treat the project as a clean Python 3.11+ codebase.
- Do not rely on old milestone files.
- Keep the first commit/documented checkpoint focused on structure and decisions.

Validation:

- Project folders exist.
- Documentation links are accurate.
- Required capabilities are represented in the architecture.

## Phase 2: Filesystem Tools

Goal: implement the business logic independent from MCP.

Deliverables:

- Implement `read_file(filepath)`.
- Implement `write_file(filepath, content)`.
- Implement `list_files(directory, extension=None)`.
- Implement `search_in_file(filepath, keyword)`.
- Add shared schemas or response models.
- Add shared error handling.
- Add logging.

Implementation notes:

- Support TXT, PDF, and DOCX reads.
- Use structured success and error responses.
- Keep functions small and focused.
- Ensure missing directories are created for writes.
- Support optional recursive listing if included in the function contract.

Validation:

- Unit tests for success and failure cases.
- Fixture files for TXT, PDF, DOCX, unsupported extension, and invalid path behavior.
- Confirm this layer can run without starting the MCP server.

## Phase 3: MCP Server

Goal: expose filesystem capabilities through the official Python MCP SDK.

Deliverables:

- Implement `filesystem_mcp_server.py`.
- Register filesystem operations as MCP tools.
- Enable tool discovery.
- Convert service-layer results to MCP responses.
- Convert service-layer exceptions to structured MCP errors.
- Add server logging and configuration.

Implementation notes:

- Keep the server thin.
- Do not place file parsing or business logic inside the server.
- Use type hints for tool inputs and outputs.

Validation:

- Server starts successfully.
- Tools are discoverable.
- Each registered tool calls the correct service-layer function.
- Error responses remain structured.

## Phase 4: MCP Client

Goal: create a client wrapper used by the matching agent.

Deliverables:

- Implement `mcp_client.py`.
- Connect to the MCP server.
- Discover tools.
- Invoke tools by name.
- Handle server, transport, and validation failures.
- Return structured responses to the caller.

Implementation notes:

- The client should not import filesystem tool modules.
- Keep the client focused on MCP communication.
- Provide a small API that the matching agent can use cleanly.

Validation:

- Client can discover server tools.
- Client can call each filesystem tool.
- Client returns structured errors when the server is unavailable or a tool call fails.

## Phase 5: Matching Agent

Goal: implement the user-facing agent that chooses MCP tools.

Deliverables:

- Implement `matching_agent.py`.
- Map supported user prompts to MCP tool calls.
- Support prompts such as:
  - "Read all resumes"
  - "Find resumes mentioning Python"
  - "Create summary for resume_john.pdf"
- Ensure all filesystem actions happen through `mcp_client.py`.

Implementation notes:

- Start with deterministic intent matching before adding more advanced LLM behavior.
- Keep prompt interpretation separate from file operation execution.
- Do not import `fs_tools.py` or `tools/` in the agent.

Validation:

- Agent tests use a fake or mocked MCP client.
- Tests prove the agent invokes MCP client methods rather than filesystem functions.
- Example prompts produce expected tool names and arguments.

## Phase 6: Directory Watching

Goal: add MCP-accessible directory monitoring.

Deliverables:

- Implement `watch_directory(directory)`.
- Use `watchdog`.
- Detect created, removed, and modified files.
- Return structured event records.
- Expose the capability through the MCP server and client.

Implementation notes:

- Avoid an indefinite blocking call for basic tool usage.
- Prefer a timeout or bounded observation window if the MCP request expects a returned response.
- Include timestamps and event types.

Validation:

- Tests create, modify, and remove files in a temporary directory.
- Tool returns expected event types.
- Invalid directory behavior is structured and predictable.

## Phase 7: Batch Processing

Goal: process multiple files efficiently and resiliently.

Deliverables:

- Implement `batch_process(filepaths)`.
- Return one structured result per file.
- Continue processing after individual failures.
- Include aggregate success and failure counts.
- Expose the capability through the MCP server and client.

Implementation notes:

- Reuse existing reader logic.
- Avoid duplicating file validation and parsing code.
- Consider concurrency only if it adds clear value and does not complicate errors.

Validation:

- Tests cover all-success, all-failure, and mixed-result batches.
- One failed file does not stop processing of the remaining files.
- Aggregate metadata matches individual results.

## Phase 8: Testing and Quality

Goal: strengthen confidence across the full system.

Deliverables:

- Complete unit tests.
- Add integration tests where practical.
- Add example files and example resumes.
- Add a demo script.
- Add example prompts.
- Run formatting and linting tools if configured.

Implementation notes:

- Keep tests deterministic.
- Use temporary directories for filesystem mutation tests.
- Avoid requiring real user files.

Validation:

- Test suite passes.
- Demo can be run from README instructions.
- Coverage includes main success and failure paths.

## Phase 9: Documentation

Goal: make the project understandable and usable.

Deliverables:

- Complete `README.md`.
- Document setup steps.
- Document environment variables.
- Document how to start the MCP server.
- Document how to run the matching agent.
- Document available MCP tools and example calls.
- Document test commands.

Implementation notes:

- Keep [context.md](context.md), [architecture.md](architecture.md), and this plan focused on their separate responsibilities.
- Put user-facing usage instructions in `README.md`.
- Put design rationale in architecture docs.

Validation:

- A new developer can follow the docs from setup through demo execution.
- Documentation does not describe direct agent-to-filesystem calls.
- Tool names and arguments match the implementation.

