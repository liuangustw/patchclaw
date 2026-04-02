"""
Tests for the JSON-file lock mechanism: acquire, release, conflict detection.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.domain.errors import PatchConflictError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _setup_approved(tmp_path: Path, patch_id: str, allowed_paths: list[str]) -> None:
    pdir = tmp_path / "state" / "patches" / "by_patch_id" / patch_id
    pdir.mkdir(parents=True)
    _write_json(pdir / "PATCH_SPEC_APPROVED.json", {
        "patch_id": patch_id,
        "problem_statement": "x",
        "intended_outcome": "y",
        "constraints": {
            "allowed_paths": allowed_paths,
            "forbidden_paths": [],
            "max_files_changed": 5,
            "max_lines_added": 200,
            "max_lines_deleted": 200,
            "required_test_commands": [],
        },
        "acceptance_criteria": [],
        "approved_at": "2025-01-01T00:00:00Z",
    })


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestLocks:
    def test_acquire_creates_lock_entry(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_approved(tmp_path, "patch-0030", ["calc.py"])
        from app.queue.locks import acquire_patch_locks
        acquire_patch_locks("patch-0030", ".")
        locks = json.loads((tmp_path / "state" / "queue" / "PATCH_LOCKS.json").read_text())
        ids = [l["patch_id"] for l in locks["locks"]]
        assert "patch-0030" in ids

    def test_release_removes_lock_entry(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_approved(tmp_path, "patch-0031", ["calc.py"])
        from app.queue.locks import acquire_patch_locks, release_patch_locks
        acquire_patch_locks("patch-0031", ".")
        release_patch_locks("patch-0031")
        locks = json.loads((tmp_path / "state" / "queue" / "PATCH_LOCKS.json").read_text())
        ids = [l["patch_id"] for l in locks["locks"]]
        assert "patch-0031" not in ids

    def test_conflict_when_paths_overlap(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_approved(tmp_path, "patch-0032", ["calc.py"])
        _setup_approved(tmp_path, "patch-0033", ["calc.py"])
        from app.queue.locks import acquire_patch_locks
        acquire_patch_locks("patch-0032", ".")
        with pytest.raises(PatchConflictError, match="patch-0032"):
            acquire_patch_locks("patch-0033", ".")

    def test_no_conflict_when_paths_disjoint(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_approved(tmp_path, "patch-0034", ["file_a.py"])
        _setup_approved(tmp_path, "patch-0035", ["file_b.py"])
        from app.queue.locks import acquire_patch_locks
        acquire_patch_locks("patch-0034", ".")
        # Should not raise
        acquire_patch_locks("patch-0035", ".")

    def test_no_conflict_when_same_paths_different_repo(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_approved(tmp_path, "patch-0036", ["calc.py"])
        _setup_approved(tmp_path, "patch-0037", ["calc.py"])
        from app.queue.locks import acquire_patch_locks
        acquire_patch_locks("patch-0036", "/repo/A")
        # Different repo — no conflict
        acquire_patch_locks("patch-0037", "/repo/B")

    def test_release_is_idempotent(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        from app.queue.locks import release_patch_locks
        # Releasing a patch that was never locked must not crash
        release_patch_locks("patch-never-locked")

    def test_lock_records_acquired_at(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_approved(tmp_path, "patch-0038", ["x.py"])
        from app.queue.locks import acquire_patch_locks
        acquire_patch_locks("patch-0038", ".")
        locks = json.loads((tmp_path / "state" / "queue" / "PATCH_LOCKS.json").read_text())
        entry = next(l for l in locks["locks"] if l["patch_id"] == "patch-0038")
        assert entry["acquired_at"]
