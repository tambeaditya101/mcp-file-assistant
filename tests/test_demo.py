import subprocess
import sys


def test_demo_script_runs_successfully() -> None:
    result = subprocess.run(
        [sys.executable, "demo.py"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0
    assert "MCP File Assistant Demo" in result.stdout
    assert "Prompt: Read all resumes" in result.stdout
    assert "Prompt: Find resumes mentioning Python" in result.stdout
    assert "Prompt: Create summary for resume_john.txt" in result.stdout

