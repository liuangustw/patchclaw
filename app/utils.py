from __future__ import annotations

import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def next_patch_id(state_dir: Path) -> str:
    base = state_dir / "patches" / "by_patch_id"
    base.mkdir(parents=True, exist_ok=True)
    ids = []
    for p in base.iterdir():
        if p.is_dir() and p.name.startswith("patch-"):
            try:
                ids.append(int(p.name.split("-")[1]))
            except Exception:
                pass
    n = max(ids, default=0) + 1
    return f"patch-{n:04d}"


def ensure_git_repo(path: Path) -> None:
    if not (path / ".git").exists():
        raise RuntimeError(f"{path} is not a git repository")


def run_command(cmd: list[str], cwd: Path) -> tuple[int, str, str]:
    proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


def copy_tree(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, dirs_exist_ok=False, ignore=shutil.ignore_patterns(
        ".patchclaw", "state", "__pycache__", ".pytest_cache", ".mypy_cache"
    ))
