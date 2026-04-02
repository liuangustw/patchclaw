from __future__ import annotations

from pathlib import Path
from app.domain.contracts import load_json, write_json


ROOT = Path(__file__).resolve().parents[2]


def state_root() -> Path:
    return ROOT / "state"


def patch_dir(patch_id: str) -> Path:
    return state_root() / "patches" / "by_patch_id" / patch_id


def patch_file(patch_id: str, filename: str) -> Path:
    return patch_dir(patch_id) / filename


def read_patch_json(patch_id: str, filename: str) -> dict:
    return load_json(patch_file(patch_id, filename))


def write_patch_json(patch_id: str, filename: str, data: dict) -> Path:
    path = patch_file(patch_id, filename)
    write_json(path, data)
    return path


def queue_file() -> Path:
    return state_root() / "queue" / "PATCH_QUEUE.json"


def locks_file() -> Path:
    return state_root() / "queue" / "PATCH_LOCKS.json"


def project_file(name: str) -> Path:
    return state_root() / "project" / name


def read_json_or_default(path: Path, default: dict) -> dict:
    if not path.exists():
        write_json(path, default)
        return default
    return load_json(path)
