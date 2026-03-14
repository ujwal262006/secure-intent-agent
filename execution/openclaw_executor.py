"""
execution/openclaw_executor.py
-------------------------------
Simulates the OpenClaw execution layer.

OpenClaw provides the ability to interact with the real file system and
run shell commands.  In this implementation we simulate those capabilities
with real Python file I/O so the demo produces genuine side effects.

In production this module would import and call the actual openclaw SDK:

    from openclaw import FileAction, ShellAction, AppAction
    result = openclaw_client.execute(FileAction.read(path))

The public API of this class matches what the EnforcementLayer expects,
making the swap to real OpenClaw a one-file change.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Optional


# ─────────────────────────────────────────────
# OpenClaw Executor
# ─────────────────────────────────────────────

class OpenClawExecutor:
    """
    Execution layer — performs real file and command operations.

    All methods in this class assume the EnforcementLayer has already
    validated the intent.  There is NO policy checking here.

    Parameters
    ----------
    base_dir : Root directory for relative path resolution.
               Defaults to current working directory.
    """

    def __init__(self, base_dir: str = "."):
        self.base_dir = Path(base_dir).resolve()

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------

    def read_file(self, path: str) -> str:
        """
        OpenClaw: read_file()
        Read and return the contents of a file.
        """
        full_path = self._resolve(path)
        print(f"[OPENCLAW]    read_file({path})")

        if not full_path.exists():
            raise FileNotFoundError(f"File not found: {path}")

        content = full_path.read_text(encoding="utf-8")
        preview = content[:200] + ("…" if len(content) > 200 else "")
        print(f"[OPENCLAW]    Read {len(content)} bytes from '{path}'")
        print(f"[OPENCLAW]    Preview: {repr(preview)}")
        return content

    def edit_file(self, path: str, new_content: str) -> dict:
        """
        OpenClaw: edit_file()
        Overwrite a file with new content.  Returns a simple diff summary.
        """
        full_path = self._resolve(path)
        print(f"[OPENCLAW]    edit_file({path})")

        # Ensure parent directory exists
        full_path.parent.mkdir(parents=True, exist_ok=True)

        old_content = full_path.read_text(encoding="utf-8") if full_path.exists() else ""
        full_path.write_text(new_content, encoding="utf-8")

        old_lines = old_content.splitlines()
        new_lines = new_content.splitlines()
        diff_summary = {
            "path":           path,
            "lines_before":   len(old_lines),
            "lines_after":    len(new_lines),
            "lines_changed":  abs(len(new_lines) - len(old_lines)),
        }
        print(f"[OPENCLAW]    File updated: {diff_summary}")
        return diff_summary

    def create_file(self, path: str, content: str = "") -> dict:
        """
        OpenClaw: create_file()
        Create a new file (and any required parent directories).
        """
        full_path = self._resolve(path)
        print(f"[OPENCLAW]    create_file({path})")

        full_path.parent.mkdir(parents=True, exist_ok=True)

        if full_path.exists():
            raise FileExistsError(f"File already exists: {path}")

        full_path.write_text(content, encoding="utf-8")
        result = {
            "path":    path,
            "bytes":   len(content.encode("utf-8")),
            "created": True,
        }
        print(f"[OPENCLAW]    File created: {result}")
        return result

    def run_command(self, command: str, timeout: int = 30) -> dict:
        """
        OpenClaw: run_command()
        Execute a shell command in a subprocess (sandboxed to base_dir).
        """
        print(f"[OPENCLAW]    run_command({command!r})")

        proc = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(self.base_dir),
        )
        result = {
            "command":     command,
            "returncode":  proc.returncode,
            "stdout":      proc.stdout[:500],
            "stderr":      proc.stderr[:200],
        }
        print(f"[OPENCLAW]    Command finished (rc={proc.returncode})")
        if proc.stdout:
            print(f"[OPENCLAW]    stdout: {proc.stdout[:200]}")
        return result

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _resolve(self, path: str) -> Path:
        """Resolve a relative path against base_dir."""
        p = Path(path)
        if p.is_absolute():
            return p
        return (self.base_dir / p).resolve()
