# Verification and Demo Guide (runnable.md)

This document provides a step-by-step guide to verify that all requirements in [docs/context.md](docs/context.md) have been successfully met, run interactive tests, and record a high-quality demonstration video.

---

## Part 1: Requirements Checklist

Here is the status of the requirements defined in [docs/context.md](docs/context.md):

| Requirement | Implementation Component | Status |
| :--- | :--- | :--- |
| **`read_file(filepath)`** (TXT, PDF, DOCX) | [fs_tools.py:L65](fs_tools.py#L65) | ✅ Verified |
| **`write_file(filepath, content)`** (with mkdirs, overwrite) | [fs_tools.py:L109](fs_tools.py#L109) | ✅ Verified |
| **`list_files(directory, extension, recursive)`** | [fs_tools.py:L159](fs_tools.py#L159) | ✅ Verified |
| **`search_in_file(filepath, keyword)`** | [fs_tools.py:L208](fs_tools.py#L208) | ✅ Verified |
| **`watch_directory(directory)`** (using watchdog) | [fs_tools.py:L233](fs_tools.py#L233) | ✅ Verified |
| **`batch_process(filepaths)`** (independent error resilience) | [fs_tools.py:L285](fs_tools.py#L285) | ✅ Verified |
| **MCP Server Layer** (FastMCP registration, error wrapping) | [filesystem_mcp_server.py](filesystem_mcp_server.py) | ✅ Verified |
| **MCP Client Layer** (Session lifecycle, call/discovery wrapping) | [mcp_client.py](mcp_client.py) | ✅ Verified |
| **Matching Agent** (Prompt intent mapper, no direct fs calls) | [matching_agent.py](matching_agent.py) | ✅ Verified |
| **Tests, Examples, and Demo** | [tests/](tests/), [examples/](examples/), [demo.py](demo.py) | ✅ Verified |

---

## Part 2: Step-by-Step Test Guide

### 1. Prerequisites and Setup
Ensure you are in the project root directory and your environment is prepared:

```bash
# 1. Create and activate a clean virtual environment
python3.11 -m venv .venv
source .venv/bin/activate

# 2. Install all dependencies (core + optional packages for PDF, DOCX, and watching)
pip install -r requirements.txt

# 3. Create the local environment file
cp .env.example .env
```

### 2. Run the Test Suite
Ensure that all unit and integration tests are passing perfectly:
```bash
python3 -m pytest -v
```

### 3. Run the CLI Matching Agent Demo
The built-in demo simulates the complete end-to-end flow:
- Prompts are interpreted by the matching agent.
- Requests are routed through the MCP Client session.
- Filesystem actions are executed through FastMCP server emulation.

```bash
python3 demo.py
```
Expected output showcases the automatic interpretation of prompts like `Read all resumes`, `Find resumes mentioning Python`, and `Create summary for resume_john.txt`.

### 4. Interactive MCP Testing with MCP Inspector
To run a fully interactive test of the server tools using a web interface:
```bash
npx @modelcontextprotocol/inspector python3 filesystem_mcp_server.py
```
This starts the MCP Inspector and opens a web page at `http://localhost:5173` (or similar). You can:
1. Click the **List Tools** button to see all registered filesystem tools.
2. Select any tool (e.g., `read_file` or `list_files`) and input parameters to test them live.

---

## Part 3: Recording the Demo Video

Follow these guidelines to record a professional demo of your MCP File Assistant:

### Preparation
1. **Screen Layout**:
   - Place a **Terminal window** on the left side of your screen.
   - Place a **Browser window** showing the **MCP Inspector** (`http://localhost:5173`) on the right side.
2. **Clean up**: Close unrelated browser tabs or applications to keep the display clean.

### Recording Steps (macOS)
1. Press `Cmd + Shift + 5` to open the macOS native screen recorder.
2. Choose **Record Selected Portion** and select the region containing your Terminal and Browser windows.
3. In **Options**, choose your preferred microphone if you want to record a voiceover explanation.
4. Click **Record**.

### Suggested Demo Flow (approx. 2-3 minutes)
1. **Introduction (15s)**:
   - Introduce the app: "This is the MCP File Assistant, built with the Python MCP SDK."
   - Point out the clean architecture boundary: The Matching Agent only communicates with the filesystem via the MCP client wrapper.
2. **Run Tests & Demo (45s)**:
   - Run `python3 -m pytest` in the terminal to show all tests passing.
   - Run `python3 demo.py` and show how the agent handles natural language prompts.
3. **Show MCP Inspector (60s)**:
   - Run `npx @modelcontextprotocol/inspector python3 filesystem_mcp_server.py`.
   - In the browser window, show the list of 6 filesystem tools (`read_file`, `write_file`, `list_files`, `search_in_file`, `watch_directory`, `batch_process`).
   - Execute one tool (e.g. `list_files` with `directory="examples/resumes"`) and show the returned JSON result.
4. **Outro (15s)**:
   - Conclude the demo and stop recording.
