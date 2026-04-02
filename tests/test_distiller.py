"""
Tests for run_issue_distiller: LLM happy path, fallback on provider error,
and the JSON extraction helper.
"""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _setup_received_patch(tmp_path: Path, patch_id: str) -> None:
    pdir = tmp_path / "state" / "patches" / "by_patch_id" / patch_id
    pdir.mkdir(parents=True)
    _write_json(pdir / "PATCH_REQUEST.json", {
        "patch_id": patch_id,
        "repo": ".",
        "title": "Fix rounding bug",
        "feedback_summary": "Checkout total rounds incorrectly.",
        "source_refs": [],
        "priority": 50,
        "created_at": "2025-01-01T00:00:00Z",
    })
    _write_json(pdir / "PATCH_STATE.json", {
        "patch_id": patch_id,
        "current_state": "RECEIVED",
        "previous_state": None,
        "allowed_next_states": ["DISTILLING"],
        "lock_status": "unlocked",
        "owner": None,
        "attempt": 0,
        "timestamps": {"created_at": "2025-01-01T00:00:00Z", "updated_at": "2025-01-01T00:00:00Z"},
    })
    (tmp_path / "state" / "audit").mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Tests: _extract_json_object
# ---------------------------------------------------------------------------

class TestExtractJsonObject:
    def test_plain_json(self):
        from app.distill.run_issue_distiller import _extract_json_object
        result = _extract_json_object('{"a": 1}')
        assert result == {"a": 1}

    def test_fenced_json(self):
        from app.distill.run_issue_distiller import _extract_json_object
        text = "```json\n{\"a\": 2}\n```"
        result = _extract_json_object(text)
        assert result == {"a": 2}

    def test_json_embedded_in_prose(self):
        from app.distill.run_issue_distiller import _extract_json_object
        text = "Here is the result:\n{\"key\": \"value\"}\nDone."
        result = _extract_json_object(text)
        assert result == {"key": "value"}

    def test_raises_when_no_json_found(self):
        from app.distill.run_issue_distiller import _extract_json_object
        with pytest.raises(ValueError, match="No JSON"):
            _extract_json_object("just some plain text")


# ---------------------------------------------------------------------------
# Tests: run_issue_distiller
# ---------------------------------------------------------------------------

class TestRunIssueDistiller:
    def test_llm_happy_path(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_received_patch(tmp_path, "patch-0040")
        llm_response = json.dumps({
            "problem_statement": "Rounding error in checkout",
            "intended_outcome": "Correct rounding",
            "candidate_paths": ["src/checkout.py"],
            "risk_notes": ["Affects payments"],
        })
        mock_provider = MagicMock()
        mock_provider.generate_text.return_value = llm_response
        with patch("app.distill.run_issue_distiller.get_provider", return_value=mock_provider):
            from app.distill.run_issue_distiller import run_issue_distiller
            draft = run_issue_distiller("patch-0040")
        assert draft["problem_statement"] == "Rounding error in checkout"
        assert "src/checkout.py" in draft["candidate_paths"]

    def test_falls_back_when_provider_fails(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_received_patch(tmp_path, "patch-0041")
        from app.providers.base import ProviderError
        mock_provider = MagicMock()
        mock_provider.generate_text.side_effect = ProviderError("network down")
        with patch("app.distill.run_issue_distiller.get_provider", return_value=mock_provider):
            from app.distill.run_issue_distiller import run_issue_distiller
            draft = run_issue_distiller("patch-0041")
        # Fallback draft must have sensible values
        assert draft["patch_id"] == "patch-0041"
        assert "fallback" in " ".join(draft.get("risk_notes", [])).lower()

    def test_falls_back_when_llm_returns_invalid_json(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_received_patch(tmp_path, "patch-0042")
        mock_provider = MagicMock()
        mock_provider.generate_text.return_value = "sorry, I cannot help with that"
        with patch("app.distill.run_issue_distiller.get_provider", return_value=mock_provider):
            from app.distill.run_issue_distiller import run_issue_distiller
            draft = run_issue_distiller("patch-0042")
        assert draft["patch_id"] == "patch-0042"

    def test_draft_written_to_disk(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_received_patch(tmp_path, "patch-0043")
        llm_response = json.dumps({
            "problem_statement": "bug",
            "intended_outcome": "fix",
            "candidate_paths": [],
            "risk_notes": [],
        })
        mock_provider = MagicMock()
        mock_provider.generate_text.return_value = llm_response
        with patch("app.distill.run_issue_distiller.get_provider", return_value=mock_provider):
            from app.distill.run_issue_distiller import run_issue_distiller
            run_issue_distiller("patch-0043")
        pdir = tmp_path / "state" / "patches" / "by_patch_id" / "patch-0043"
        assert (pdir / "PATCH_SPEC_DRAFT.json").exists()

    def test_state_advances_to_awaiting_approval(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_received_patch(tmp_path, "patch-0044")
        mock_provider = MagicMock()
        mock_provider.generate_text.return_value = json.dumps({
            "problem_statement": "p", "intended_outcome": "o",
            "candidate_paths": [], "risk_notes": [],
        })
        with patch("app.distill.run_issue_distiller.get_provider", return_value=mock_provider):
            from app.distill.run_issue_distiller import run_issue_distiller
            run_issue_distiller("patch-0044")
        pdir = tmp_path / "state" / "patches" / "by_patch_id" / "patch-0044"
        state = json.loads((pdir / "PATCH_STATE.json").read_text())
        assert state["current_state"] == "AWAITING_HUMAN_APPROVAL"
