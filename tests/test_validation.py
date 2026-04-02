"""
Tests for:
  - schema validation wired into write_json (contracts.py)
  - approve_patch input validation
  - create_patch_request input validation
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.domain.errors import ConstraintViolationError


# ── helpers ────────────────────────────────────────────────────────────────

def _write_raw(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _base_state(patch_id: str) -> dict:
    return {
        "patch_id": patch_id,
        "current_state": "AWAITING_HUMAN_APPROVAL",
        "previous_state": "DRAFT_READY",
        "allowed_next_states": ["APPROVED", "CANCELLED"],
        "lock_status": "unlocked",
        "owner": None,
        "attempt": 0,
        "timestamps": {"created_at": "2025-01-01T00:00:00Z", "updated_at": "2025-01-01T00:00:00Z"},
    }


def _base_draft(patch_id: str) -> dict:
    return {
        "patch_id": patch_id,
        "problem_statement": "Rounding bug",
        "intended_outcome": "Correct rounding",
        "candidate_paths": [],
        "risk_notes": [],
    }


def _setup_for_approve(tmp_path: Path, patch_id: str) -> None:
    pdir = tmp_path / "state" / "patches" / "by_patch_id" / patch_id
    pdir.mkdir(parents=True)
    _write_raw(pdir / "PATCH_STATE.json", _base_state(patch_id))
    _write_raw(pdir / "PATCH_SPEC_DRAFT.json", _base_draft(patch_id))
    (tmp_path / "state" / "audit").mkdir(parents=True, exist_ok=True)


# ══════════════════════════════════════════════════════════════════════════
#  Schema validation via write_json
# ══════════════════════════════════════════════════════════════════════════

class TestSchemaValidation:
    def test_valid_patch_request_passes(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        from app.domain.contracts import write_json
        path = tmp_path / "PATCH_REQUEST.json"
        valid = {
            "patch_id": "patch-0001",
            "repo": ".",
            "title": "Fix bug",
            "feedback_summary": "Details",
            "source_refs": [],
            "priority": 50,
            "created_at": "2025-01-01T00:00:00Z",
        }
        write_json(path, valid)  # must not raise
        assert path.exists()

    def test_invalid_patch_request_raises_value_error(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        from app.domain.contracts import write_json
        path = tmp_path / "PATCH_REQUEST.json"
        # Missing required 'title' field
        invalid = {
            "patch_id": "patch-0001",
            "repo": ".",
            "feedback_summary": "Details",
            "source_refs": [],
            "priority": 50,
            "created_at": "2025-01-01T00:00:00Z",
        }
        with pytest.raises(ValueError, match="Schema validation failed"):
            write_json(path, invalid)

    def test_tmp_file_not_left_on_validation_failure(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        from app.domain.contracts import write_json
        path = tmp_path / "PATCH_REQUEST.json"
        invalid = {"patch_id": "patch-0001"}  # missing required fields
        try:
            write_json(path, invalid)
        except ValueError:
            pass
        # The .tmp file must not be left behind
        assert not path.with_suffix(".json.tmp").exists()

    def test_unknown_filename_skips_validation(self, tmp_path):
        from app.domain.contracts import write_json
        path = tmp_path / "SOME_UNKNOWN.json"
        # Any dict should pass — no schema registered for this name
        write_json(path, {"anything": "goes"})
        assert path.exists()

    def test_patch_transaction_accepts_snapshot_path(self, monkeypatch, tmp_path):
        """snapshot_path must be in the schema (our earlier fix)."""
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        from app.domain.contracts import write_json
        path = tmp_path / "PATCH_TRANSACTION.json"
        txn = {
            "patch_id": "patch-0001",
            "workspace_path": "/tmp/ws",
            "snapshot_path": "/tmp/snap",    # <-- our added field
            "snapshot_id": "patch-0001",
            "branch_name": "patchclaw/patch-0001",
            "started_at": "2025-01-01T00:00:00Z",
            "ended_at": None,
            "base_commit": None,
            "result_commit": None,
        }
        write_json(path, txn)  # must not raise additionalProperties error
        assert path.exists()


# ══════════════════════════════════════════════════════════════════════════
#  approve_patch input validation
# ══════════════════════════════════════════════════════════════════════════

class TestApprovePatchValidation:
    def test_empty_allowed_paths_raises(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_for_approve(tmp_path, "patch-0080")
        from app.approval.record_review_decision import approve_patch
        with pytest.raises(ConstraintViolationError, match="allowed_paths"):
            approve_patch("patch-0080", allowed_paths=[], required_tests=[])

    def test_whitespace_only_paths_treated_as_empty(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_for_approve(tmp_path, "patch-0081")
        from app.approval.record_review_decision import approve_patch
        with pytest.raises(ConstraintViolationError, match="allowed_paths"):
            approve_patch("patch-0081", allowed_paths=["  ", "\t"], required_tests=[])

    def test_contradictory_allowed_forbidden_raises(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_for_approve(tmp_path, "patch-0082")
        from app.approval.record_review_decision import approve_patch
        with pytest.raises(ConstraintViolationError, match="forbidden"):
            approve_patch(
                "patch-0082",
                allowed_paths=["infra/main.tf"],
                required_tests=[],
                forbidden_paths=["infra/"],
            )

    def test_negative_max_files_raises(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_for_approve(tmp_path, "patch-0083")
        from app.approval.record_review_decision import approve_patch
        with pytest.raises(ConstraintViolationError, match="max_files_changed"):
            approve_patch("patch-0083", allowed_paths=["x.py"], required_tests=[], max_files_changed=0)

    def test_negative_max_lines_raises(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_for_approve(tmp_path, "patch-0084")
        from app.approval.record_review_decision import approve_patch
        with pytest.raises(ConstraintViolationError, match="non-negative"):
            approve_patch("patch-0084", allowed_paths=["x.py"], required_tests=[], max_lines_added=-1)

    def test_valid_approval_succeeds(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_for_approve(tmp_path, "patch-0085")
        from app.approval.record_review_decision import approve_patch
        approve_patch("patch-0085", allowed_paths=["calc.py"], required_tests=["pytest tests/"])
        pdir = tmp_path / "state" / "patches" / "by_patch_id" / "patch-0085"
        assert (pdir / "PATCH_SPEC_APPROVED.json").exists()
        approved = json.loads((pdir / "PATCH_SPEC_APPROVED.json").read_text())
        assert approved["constraints"]["allowed_paths"] == ["calc.py"]

    def test_paths_are_stripped(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_for_approve(tmp_path, "patch-0086")
        from app.approval.record_review_decision import approve_patch
        approve_patch("patch-0086", allowed_paths=["  calc.py  ", " test_calc.py "], required_tests=[])
        pdir = tmp_path / "state" / "patches" / "by_patch_id" / "patch-0086"
        approved = json.loads((pdir / "PATCH_SPEC_APPROVED.json").read_text())
        assert "calc.py" in approved["constraints"]["allowed_paths"]
        assert "test_calc.py" in approved["constraints"]["allowed_paths"]


# ══════════════════════════════════════════════════════════════════════════
#  create_patch_request input validation
# ══════════════════════════════════════════════════════════════════════════

class TestCreatePatchRequestValidation:
    def test_empty_title_raises(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        from app.intake.create_patch_request import create_patch_request
        with pytest.raises(ValueError, match="title"):
            create_patch_request(title="", summary="Some summary")

    def test_whitespace_title_raises(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        from app.intake.create_patch_request import create_patch_request
        with pytest.raises(ValueError, match="title"):
            create_patch_request(title="   ", summary="Some summary")

    def test_empty_summary_raises(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        from app.intake.create_patch_request import create_patch_request
        with pytest.raises(ValueError, match="summary"):
            create_patch_request(title="Fix bug", summary="")

    def test_title_too_long_raises(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        from app.intake.create_patch_request import create_patch_request
        with pytest.raises(ValueError, match="200"):
            create_patch_request(title="x" * 201, summary="desc")

    def test_priority_out_of_range_raises(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        from app.intake.create_patch_request import create_patch_request
        with pytest.raises(ValueError, match="priority"):
            create_patch_request(title="Fix", summary="desc", priority=101)

    def test_valid_request_returns_patch_id(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        (tmp_path / "state" / "audit").mkdir(parents=True, exist_ok=True)
        from app.intake.create_patch_request import create_patch_request
        patch_id = create_patch_request(title="Fix rounding", summary="Checkout bug")
        assert patch_id.startswith("patch-")

    def test_patch_id_increments(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        (tmp_path / "state" / "audit").mkdir(parents=True, exist_ok=True)
        from app.intake.create_patch_request import create_patch_request
        id1 = create_patch_request(title="Fix A", summary="desc A")
        id2 = create_patch_request(title="Fix B", summary="desc B")
        assert id1 != id2
        n1 = int(id1.split("-")[1])
        n2 = int(id2.split("-")[1])
        assert n2 == n1 + 1

    def test_title_is_stripped_before_save(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        (tmp_path / "state" / "audit").mkdir(parents=True, exist_ok=True)
        from app.intake.create_patch_request import create_patch_request
        patch_id = create_patch_request(title="  Fix rounding  ", summary="desc")
        pdir = tmp_path / "state" / "patches" / "by_patch_id" / patch_id
        req = json.loads((pdir / "PATCH_REQUEST.json").read_text())
        assert req["title"] == "Fix rounding"
