"""
Tests for scope_checks: approved-path enforcement, forbidden-path blocking,
and numstat line counting.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from app.domain.errors import ConstraintViolationError


# ---------------------------------------------------------------------------
# Helper: build minimal JSON fixtures under a temp state root
# ---------------------------------------------------------------------------

def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _setup_patch(tmp_path: Path, patch_id: str, allowed_paths: list[str],
                 forbidden_paths: list[str] | None = None,
                 max_files: int = 5, max_add: int = 200, max_del: int = 200,
                 workspace_exists: bool = True) -> Path:
    pdir = tmp_path / "state" / "patches" / "by_patch_id" / patch_id
    workspace = tmp_path / "ws" / patch_id
    if workspace_exists:
        workspace.mkdir(parents=True)

    approved = {
        "patch_id": patch_id,
        "problem_statement": "x",
        "intended_outcome": "y",
        "constraints": {
            "allowed_paths": allowed_paths,
            "forbidden_paths": forbidden_paths or [],
            "max_files_changed": max_files,
            "max_lines_added": max_add,
            "max_lines_deleted": max_del,
            "required_test_commands": [],
        },
        "acceptance_criteria": [],
        "approved_at": "2025-01-01T00:00:00Z",
    }
    txn = {
        "patch_id": patch_id,
        "workspace_path": str(workspace),
        "snapshot_path": str(tmp_path / "snap" / patch_id),
        "snapshot_id": patch_id,
        "branch_name": "x",
        "started_at": "2025-01-01T00:00:00Z",
    }
    _write_json(pdir / "PATCH_SPEC_APPROVED.json", approved)
    _write_json(pdir / "PATCH_TRANSACTION.json", txn)
    return workspace


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestScopeChecks:

    def _patch_store(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)

    def _mock_git(self, name_only_stdout: str, numstat_stdout: str = ""):
        """Return a side_effect for run_command covering both git calls."""
        def _run(cmd, cwd):
            if "--name-only" in cmd:
                return 0, name_only_stdout, ""
            if "--numstat" in cmd:
                return 0, numstat_stdout, ""
            return 0, "", ""
        return _run

    def test_passes_when_files_are_in_scope(self, monkeypatch, tmp_path):
        self._patch_store(monkeypatch, tmp_path)
        _setup_patch(tmp_path, "patch-0010", allowed_paths=["calc.py"])
        monkeypatch.setattr(
            "app.verify.scope_checks.run_command",
            self._mock_git("calc.py\n", "2\t1\tcalc.py\n"),
        )
        from app.verify.scope_checks import run_scope_checks
        result = run_scope_checks("patch-0010")
        assert result["status"] == "pass"
        assert "calc.py" in result["changed_files"]

    def test_fails_when_file_out_of_scope(self, monkeypatch, tmp_path):
        self._patch_store(monkeypatch, tmp_path)
        _setup_patch(tmp_path, "patch-0011", allowed_paths=["calc.py"])
        monkeypatch.setattr(
            "app.verify.scope_checks.run_command",
            self._mock_git("calc.py\nsecrets.py\n", "1\t0\tcalc.py\n1\t0\tsecrets.py\n"),
        )
        from app.verify.scope_checks import run_scope_checks
        with pytest.raises(ConstraintViolationError, match="unapproved"):
            run_scope_checks("patch-0011")

    def test_fails_when_forbidden_path_touched(self, monkeypatch, tmp_path):
        self._patch_store(monkeypatch, tmp_path)
        _setup_patch(tmp_path, "patch-0012",
                     allowed_paths=["calc.py", ".github/workflows/ci.yml"],
                     forbidden_paths=[".github/workflows/"])
        monkeypatch.setattr(
            "app.verify.scope_checks.run_command",
            self._mock_git("calc.py\n.github/workflows/ci.yml\n", "1\t0\tcalc.py\n1\t0\t.github/workflows/ci.yml\n"),
        )
        from app.verify.scope_checks import run_scope_checks
        with pytest.raises(ConstraintViolationError, match="forbidden"):
            run_scope_checks("patch-0012")

    def test_fails_when_too_many_files_changed(self, monkeypatch, tmp_path):
        self._patch_store(monkeypatch, tmp_path)
        files = [f"file{i}.py" for i in range(6)]
        _setup_patch(tmp_path, "patch-0013", allowed_paths=files, max_files=5)
        name_only = "\n".join(files) + "\n"
        numstat = "".join(f"1\t0\t{f}\n" for f in files)
        monkeypatch.setattr(
            "app.verify.scope_checks.run_command",
            self._mock_git(name_only, numstat),
        )
        from app.verify.scope_checks import run_scope_checks
        with pytest.raises(ConstraintViolationError, match="Too many files"):
            run_scope_checks("patch-0013")

    def test_fails_when_too_many_lines_added(self, monkeypatch, tmp_path):
        self._patch_store(monkeypatch, tmp_path)
        _setup_patch(tmp_path, "patch-0014", allowed_paths=["big.py"], max_add=10)
        monkeypatch.setattr(
            "app.verify.scope_checks.run_command",
            self._mock_git("big.py\n", "999\t0\tbig.py\n"),
        )
        from app.verify.scope_checks import run_scope_checks
        with pytest.raises(ConstraintViolationError, match="lines added"):
            run_scope_checks("patch-0014")

    def test_fails_when_workspace_missing(self, monkeypatch, tmp_path):
        self._patch_store(monkeypatch, tmp_path)
        _setup_patch(tmp_path, "patch-0015", allowed_paths=["x.py"], workspace_exists=False)
        from app.verify.scope_checks import run_scope_checks
        with pytest.raises(ConstraintViolationError, match="Workspace"):
            run_scope_checks("patch-0015")

    def test_fails_when_no_changes_found(self, monkeypatch, tmp_path):
        self._patch_store(monkeypatch, tmp_path)
        _setup_patch(tmp_path, "patch-0016", allowed_paths=["calc.py"])
        monkeypatch.setattr(
            "app.verify.scope_checks.run_command",
            self._mock_git("", ""),
        )
        from app.verify.scope_checks import run_scope_checks
        with pytest.raises(ConstraintViolationError, match="No applied changes"):
            run_scope_checks("patch-0016")


class TestParseNumstat:
    def test_counts_added_and_deleted(self):
        from app.verify.scope_checks import _parse_numstat
        stdout = "10\t2\tfile_a.py\n5\t3\tfile_b.py\n"
        added, deleted = _parse_numstat(stdout)
        assert added == 15
        assert deleted == 5

    def test_skips_binary_lines(self):
        from app.verify.scope_checks import _parse_numstat
        stdout = "-\t-\tsome_binary.png\n4\t1\tcode.py\n"
        added, deleted = _parse_numstat(stdout)
        assert added == 4
        assert deleted == 1

    def test_empty_stdout(self):
        from app.verify.scope_checks import _parse_numstat
        assert _parse_numstat("") == (0, 0)
