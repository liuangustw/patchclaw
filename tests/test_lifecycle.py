"""
Integration tests for advance_patch_state — exercises real JSON reads/writes
against a temp directory so nothing touches the project's actual state/.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest


# ---------------------------------------------------------------------------
# Fixture: isolated state directory wired into json_store
# ---------------------------------------------------------------------------

@pytest.fixture()
def state_dir(tmp_path, monkeypatch):
    """
    Create a minimal PATCH_STATE.json under tmp_path and redirect
    json_store.ROOT so all reads/writes land in tmp_path.
    """
    import app.storage.json_store as store
    monkeypatch.setattr(store, "ROOT", tmp_path)
    return tmp_path


def _make_patch(state_dir: Path, patch_id: str, current_state: str, allowed_next: list[str]) -> None:
    pdir = state_dir / "state" / "patches" / "by_patch_id" / patch_id
    pdir.mkdir(parents=True)
    state = {
        "patch_id": patch_id,
        "current_state": current_state,
        "previous_state": None,
        "allowed_next_states": allowed_next,
        "lock_status": "unlocked",
        "owner": None,
        "attempt": 0,
        "timestamps": {"created_at": "2025-01-01T00:00:00Z", "updated_at": "2025-01-01T00:00:00Z"},
    }
    (pdir / "PATCH_STATE.json").write_text(json.dumps(state), encoding="utf-8")
    # Stub out audit so it doesn't need its own dir
    audit_dir = state_dir / "state" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestAdvancePatchState:
    def test_valid_transition_persists(self, state_dir):
        _make_patch(state_dir, "patch-0001", "RECEIVED", ["DISTILLING"])
        from app.orchestrator.lifecycle import advance_patch_state
        result = advance_patch_state("patch-0001", "DISTILLING")
        assert result["current_state"] == "DISTILLING"
        assert result["previous_state"] == "RECEIVED"

    def test_state_file_updated_on_disk(self, state_dir):
        _make_patch(state_dir, "patch-0002", "RECEIVED", ["DISTILLING"])
        from app.orchestrator.lifecycle import advance_patch_state
        advance_patch_state("patch-0002", "DISTILLING")
        pdir = state_dir / "state" / "patches" / "by_patch_id" / "patch-0002"
        on_disk = json.loads((pdir / "PATCH_STATE.json").read_text())
        assert on_disk["current_state"] == "DISTILLING"

    def test_invalid_transition_raises_and_does_not_write(self, state_dir):
        from app.domain.errors import InvalidTransitionError
        _make_patch(state_dir, "patch-0003", "RECEIVED", ["DISTILLING"])
        from app.orchestrator.lifecycle import advance_patch_state
        with pytest.raises(InvalidTransitionError):
            advance_patch_state("patch-0003", "COMPLETED")
        pdir = state_dir / "state" / "patches" / "by_patch_id" / "patch-0003"
        on_disk = json.loads((pdir / "PATCH_STATE.json").read_text())
        # State must not have changed
        assert on_disk["current_state"] == "RECEIVED"

    def test_allowed_next_states_updated(self, state_dir):
        _make_patch(state_dir, "patch-0004", "RECEIVED", ["DISTILLING"])
        from app.orchestrator.lifecycle import advance_patch_state
        result = advance_patch_state("patch-0004", "DISTILLING")
        assert "DRAFT_READY" in result["allowed_next_states"]
        assert "FAILED" in result["allowed_next_states"]

    def test_timestamps_updated(self, state_dir):
        _make_patch(state_dir, "patch-0005", "RECEIVED", ["DISTILLING"])
        from app.orchestrator.lifecycle import advance_patch_state
        result = advance_patch_state("patch-0005", "DISTILLING")
        assert result["timestamps"]["updated_at"] != "2025-01-01T00:00:00Z"
