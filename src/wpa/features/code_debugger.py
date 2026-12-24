"""Debug and fix code automatically — with a safety net.

Loop: run the failing command -> send the error + relevant files to a
fixer (local Ollama by default) -> apply the proposed file replacements
-> re-run. Guard rails:

- Every touched file is backed up first; if the fix makes things worse
  (command still fails after the final attempt), originals are restored.
- The fixer may only rewrite files inside the project directory.
- At most ``max_attempts`` rounds, then it reports instead of looping.
- The command runs without a shell, from an argument list.
"""

from __future__ import annotations

import json
import os
import shlex
import sys
import subprocess
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

# fixer(error_output, {relative_path: source}) -> {relative_path: new_source}
Fixer = Callable[[str, dict[str, str]], dict[str, str]]


@dataclass
class DebugResult:
    fixed: bool
    attempts: int
    changed_files: list[str] = field(default_factory=list)
    final_output: str = ""
    restored: bool = False

    def __str__(self) -> str:
        if self.fixed:
            return (
                f"Fixed after {self.attempts} attempt(s). "
                f"Changed: {', '.join(self.changed_files) or 'nothing'}."
            )
        note = " Original files were restored." if self.restored else ""
        return (
            f"Could not fix it in {self.attempts} attempt(s).{note}\n"
            f"Last output:\n{self.final_output[-1500:]}"
        )


def _run(command: list[str], cwd: Path, timeout: int = 180) -> tuple[bool, str]:
    # Avoid stale .pyc files masking a same-size fix (a - b -> a + b).
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    proc = subprocess.run(
        command, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env
    )
    return proc.returncode == 0, (proc.stdout + "\n" + proc.stderr).strip()


def _collect_sources(project: Path, error: str, limit: int = 6) -> dict[str, str]:
    """Files named in the traceback first, then other small .py files."""
    mentioned = [
        p for p in project.rglob("*.py") if p.name in error and ".venv" not in p.parts
    ]
    others = [
        p
        for p in project.rglob("*.py")
        if p not in mentioned and ".venv" not in p.parts and p.stat().st_size < 30_000
    ]
    chosen = (mentioned + others)[:limit]
    return {
        str(p.relative_to(project)): p.read_text(encoding="utf-8", errors="ignore")
        for p in chosen
    }


def ollama_fixer(model: str | None = None) -> Fixer:
    """Default fixer: asks the local Ollama model for corrected files as JSON."""
    model = model or os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
    base = os.getenv("OLLAMA_API_URL", "http://localhost:11434").rstrip("/")

    def fix(error: str, sources: dict[str, str]) -> dict[str, str]:
        files_blob = "\n\n".join(
            f"### {name}\n```python\n{src}\n```" for name, src in sources.items()
        )
        prompt = (
            "You are fixing a failing Python project. Reply with ONLY a JSON "
            "object mapping each file path you change to its complete corrected "
            "contents. Change as little as possible. No explanations.\n\n"
            f"ERROR OUTPUT:\n{error[-1500:]}\n\nFILES:\n{files_blob}"
        )
        payload = json.dumps(
            {
                "model": model,
                "prompt": prompt,
                "stream": False,
                "format": "json",
                # Small local models on low-RAM laptops time out with
                # default context/output sizes; keep both tight.
                "options": {"temperature": 0, "num_ctx": 2048, "num_predict": 512},
                "keep_alive": "10m",
            }
        ).encode()
        req = urllib.request.Request(
            f"{base}/api/generate", data=payload,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=300) as resp:
            reply = json.loads(resp.read())["response"]
        changes = json.loads(reply)
        return {str(k): str(v) for k, v in changes.items()}

    return fix


def debug_and_fix(
    project_dir: str,
    command: str = "python -m pytest -q",
    max_attempts: int = 3,
    fixer: Fixer | None = None,
) -> DebugResult:
    project = Path(project_dir).expanduser().resolve()
    if not project.is_dir():
        return DebugResult(False, 0, final_output=f"Project not found: {project}")
    argv = shlex.split(command or "", posix=os.name != "nt")
    if not argv:
        argv = [sys.executable, "-m", "unittest", "discover", "-v"]
    # Run tests with the same interpreter WPA itself uses, so the project's
    # venv packages are available instead of whatever 'python' is on PATH.
    if argv and argv[0] in {"python", "python3", "py"}:
        argv[0] = sys.executable
    if argv and Path(argv[0]).name.lower() in {"pytest", "pytest.exe"}:
        argv = [sys.executable, "-m", "pytest", *argv[1:]]
    if argv:
        import shutil
        if not Path(argv[0]).exists() and not shutil.which(argv[0]):
            # Classifier invented a command that does not exist here;
            # fall back to the standard-library test runner.
            argv = [sys.executable, "-m", "unittest", "discover", "-v"]
    fix = fixer or ollama_fixer()

    ok, output = _run(argv, project)
    if not ok and "No module named pytest" in output:
        # pytest is optional; unittest ships with Python.
        argv = [sys.executable, "-m", "unittest", "discover", "-v"]
        ok, output = _run(argv, project)
    if ok:
        return DebugResult(True, 0, final_output=output)

    backups: dict[Path, str] = {}
    changed: list[str] = []
    for attempt in range(1, max_attempts + 1):
        try:
            changes = fix(output, _collect_sources(project, output))
        except Exception as exc:
            output = f"Fixer failed: {exc}\n{output}"
            break
        if not changes:
            break
        for rel, new_source in changes.items():
            target = (project / rel).resolve()
            if project not in target.parents and target != project:
                continue  # never write outside the project
            if target not in backups and target.exists():
                backups[target] = target.read_text(encoding="utf-8", errors="ignore")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(new_source, encoding="utf-8")
            if rel not in changed:
                changed.append(rel)
        ok, output = _run(argv, project)
        if ok:
            return DebugResult(True, attempt, changed, output)

    # Still failing: restore originals so the project is no worse than before.
    for target, original in backups.items():
        target.write_text(original, encoding="utf-8")
    return DebugResult(False, max_attempts, changed, output, restored=bool(backups))
