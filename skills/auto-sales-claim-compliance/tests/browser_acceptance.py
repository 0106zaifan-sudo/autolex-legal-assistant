"""Stable CI entry point for the current chat UI browser suite."""
from pathlib import Path
import runpy

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parents[1] / "frontend/tests/workspace_browser.py"), run_name="__main__")
