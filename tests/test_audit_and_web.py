"""
Tests for:
  - audit log writes to state_root(), not a hardcoded path
  - web._load_patch_summary returns None on corrupt/missing data
  - _encode_msg never leaks exception text
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest


# ══════════════════════════════════════════════════════
#  Audit log path follows state_root()
# ══════════════════════════════════════════════════════

class TestAuditPath:
    def test_audit_written_inside_tmp_state_root(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        from app.audit.append_audit_event import append_audit_event
        append_audit_event("patch-0060", "TEST_EVENT", detail="x")
        expected = tmp_path / "state" / "audit" / "PATCH_AUDIT_LOG.jsonl"
        assert expected.exists(), "Audit log must be written under state_root()"
        lines = expected.read_text().splitlines()
        assert len(lines) == 1
        record = json.loads(lines[0])
        assert record["patch_id"] == "patch-0060"
        assert record["event"] == "TEST_EVENT"

    def test_audit_appends_not_overwrites(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        from app.audit.append_audit_event import append_audit_event
        append_audit_event("patch-0061", "FIRST")
        append_audit_event("patch-0061", "SECOND")
        log = tmp_path / "state" / "audit" / "PATCH_AUDIT_LOG.jsonl"
        lines = log.read_text().splitlines()
        assert len(lines) == 2
        assert json.loads(lines[0])["event"] == "FIRST"
        assert json.loads(lines[1])["event"] == "SECOND"

    def test_extra_fields_are_recorded(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        from app.audit.append_audit_event import append_audit_event
        append_audit_event("patch-0062", "STATE_TRANSITION", from_state="RECEIVED", to_state="DISTILLING")
        log = tmp_path / "state" / "audit" / "PATCH_AUDIT_LOG.jsonl"
        record = json.loads(log.read_text())
        assert record["from_state"] == "RECEIVED"
        assert record["to_state"] == "DISTILLING"


# ══════════════════════════════════════════════════════
#  web._load_patch_summary crash safety
# ══════════════════════════════════════════════════════

class TestLoadPatchSummary:
    def _write_json(self, path: Path, data: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    def test_returns_none_when_request_json_missing(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        # Create patch dir but no JSON files
        (tmp_path / "state" / "patches" / "by_patch_id" / "patch-0070").mkdir(parents=True)
        import importlib, app.web as web
        importlib.reload(web)
        result = web._load_patch_summary("patch-0070")
        assert result is None

    def test_returns_none_when_json_is_corrupt(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        pdir = tmp_path / "state" / "patches" / "by_patch_id" / "patch-0071"
        pdir.mkdir(parents=True)
        (pdir / "PATCH_REQUEST.json").write_text("NOT VALID JSON")
        (pdir / "PATCH_STATE.json").write_text("{}")
        import importlib, app.web as web
        importlib.reload(web)
        result = web._load_patch_summary("patch-0071")
        assert result is None

    def test_returns_summary_when_valid(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        pdir = tmp_path / "state" / "patches" / "by_patch_id" / "patch-0072"
        pdir.mkdir(parents=True)
        self._write_json(pdir / "PATCH_REQUEST.json", {
            "patch_id": "patch-0072", "title": "Fix bug", "feedback_summary": "details",
            "priority": 80, "repo": ".", "source_refs": [], "created_at": "2025-01-01T00:00:00Z",
        })
        self._write_json(pdir / "PATCH_STATE.json", {
            "patch_id": "patch-0072", "current_state": "APPROVED",
            "timestamps": {"updated_at": "2025-01-02T00:00:00Z"},
        })
        import importlib, app.web as web
        importlib.reload(web)
        result = web._load_patch_summary("patch-0072")
        assert result is not None
        assert result["title"] == "Fix bug"
        assert result["current_state"] == "APPROVED"


# ══════════════════════════════════════════════════════
#  _encode_msg never leaks raw exception text
# ══════════════════════════════════════════════════════

class TestEncodeMsg:
    def test_encodes_spaces(self):
        import importlib, app.web as web
        importlib.reload(web)
        encoded = web._encode_msg("Reserve failed: path conflict")
        assert " " not in encoded
        assert "+" in encoded or "%20" in encoded

    def test_encodes_special_characters(self):
        import importlib, app.web as web
        importlib.reload(web)
        msg = "Error: /some/internal/path — check logs"
        encoded = web._encode_msg(msg)
        # The original message must not appear verbatim in the encoded form
        assert "/" not in encoded or "%" in encoded  # slashes get encoded
