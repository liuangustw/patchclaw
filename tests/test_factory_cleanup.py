from __future__ import annotations

from pathlib import Path

import pytest

import app.storage.json_store as store
from app.domain.errors import InvalidTransitionError
from app.execution.cleanup import cleanup_patch
from app.providers.base import LLMProviderName, ProviderConfigurationError
from app.providers.factory import _normalize_provider_name


def test_normalize_provider_name_defaults_to_openai(monkeypatch):
    monkeypatch.delenv("PATCHCLAW_LLM_PROVIDER", raising=False)
    assert _normalize_provider_name(None) is LLMProviderName.OPENAI


def test_normalize_provider_name_strips_and_validates(monkeypatch):
    monkeypatch.setenv("PATCHCLAW_LLM_PROVIDER", "  gemini  ")
    assert _normalize_provider_name(None) is LLMProviderName.GEMINI


def test_normalize_provider_name_rejects_unknown(monkeypatch):
    monkeypatch.setenv("PATCHCLAW_LLM_PROVIDER", " banana ")
    with pytest.raises(ProviderConfigurationError, match="Unsupported provider"):
        _normalize_provider_name(None)


def test_cleanup_patch_removes_workspace_only_for_terminal_state(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "ROOT", tmp_path)
    patch_id = "patch_cleanup_ok"
    workspace = tmp_path / ".patchclaw" / "workspaces" / patch_id
    snapshot = tmp_path / ".patchclaw" / "snapshots" / patch_id
    workspace.mkdir(parents=True)
    snapshot.mkdir(parents=True)
    (workspace / "file.txt").write_text("w", encoding="utf-8")
    (snapshot / "file.txt").write_text("s", encoding="utf-8")

    store.write_patch_json(patch_id, "PATCH_STATE.json", {
        "patch_id": patch_id,
        "current_state": "COMPLETED",
        "previous_state": "FINALIZING",
        "allowed_next_states": [],
        "lock_status": "unlocked",
        "owner": None,
        "attempt": 0,
        "timestamps": {"created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z", "COMPLETED": "2026-01-01T00:00:00Z"},
    })
    store.write_patch_json(patch_id, "PATCH_TRANSACTION.json", {
        "patch_id": patch_id,
        "workspace_path": str(workspace),
        "snapshot_path": str(snapshot),
        "snapshot_id": patch_id,
        "branch_name": f"patchclaw/{patch_id}",
        "started_at": "2026-01-01T00:00:00Z",
        "ended_at": None,
        "base_commit": None,
        "result_commit": None,
    })

    result = cleanup_patch(patch_id)

    assert result["workspace_removed"] is True
    assert result["snapshot_removed"] is False
    assert not workspace.exists()
    assert snapshot.exists()


def test_cleanup_patch_can_remove_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "ROOT", tmp_path)
    patch_id = "patch_cleanup_snapshot"
    workspace = tmp_path / ".patchclaw" / "workspaces" / patch_id
    snapshot = tmp_path / ".patchclaw" / "snapshots" / patch_id
    workspace.mkdir(parents=True)
    snapshot.mkdir(parents=True)

    store.write_patch_json(patch_id, "PATCH_STATE.json", {
        "patch_id": patch_id,
        "current_state": "ROLLED_BACK",
        "previous_state": "FAILED",
        "allowed_next_states": [],
        "lock_status": "unlocked",
        "owner": None,
        "attempt": 0,
        "timestamps": {"created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z", "ROLLED_BACK": "2026-01-01T00:00:00Z"},
    })
    store.write_patch_json(patch_id, "PATCH_TRANSACTION.json", {
        "patch_id": patch_id,
        "workspace_path": str(workspace),
        "snapshot_path": str(snapshot),
        "snapshot_id": patch_id,
        "branch_name": f"patchclaw/{patch_id}",
        "started_at": "2026-01-01T00:00:00Z",
        "ended_at": None,
        "base_commit": None,
        "result_commit": None,
    })

    result = cleanup_patch(patch_id, remove_snapshot=True)

    assert result["workspace_removed"] is True
    assert result["snapshot_removed"] is True
    assert not workspace.exists()
    assert not snapshot.exists()


def test_cleanup_patch_rejects_non_terminal_state(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "ROOT", tmp_path)
    patch_id = "patch_cleanup_busy"
    workspace = tmp_path / ".patchclaw" / "workspaces" / patch_id
    workspace.mkdir(parents=True)

    store.write_patch_json(patch_id, "PATCH_STATE.json", {
        "patch_id": patch_id,
        "current_state": "EXECUTING",
        "previous_state": "RESERVED",
        "allowed_next_states": ["VERIFYING", "FAILED", "ROLLED_BACK"],
        "lock_status": "locked",
        "owner": "worker-1",
        "attempt": 1,
        "timestamps": {"created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z", "EXECUTING": "2026-01-01T00:00:00Z"},
    })
    store.write_patch_json(patch_id, "PATCH_TRANSACTION.json", {
        "patch_id": patch_id,
        "workspace_path": str(workspace),
        "snapshot_path": str(workspace.parent.parent / "snapshots" / patch_id),
        "snapshot_id": patch_id,
        "branch_name": f"patchclaw/{patch_id}",
        "started_at": "2026-01-01T00:00:00Z",
        "ended_at": None,
        "base_commit": None,
        "result_commit": None,
    })

    with pytest.raises(InvalidTransitionError, match="Cannot cleanup patch"):
        cleanup_patch(patch_id)
