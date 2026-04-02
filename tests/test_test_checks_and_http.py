"""
Tests for:
  - run_required_tests: command execution, pass/fail aggregation
  - http_post_json: retry logic, 4xx no-retry, 5xx retry, body read-once
"""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import pytest

from app.providers.base import ProviderResponseError


# ══════════════════════════════════════════════════════
#  run_required_tests
# ══════════════════════════════════════════════════════

def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _setup_test_check_patch(tmp_path: Path, patch_id: str, commands: list[str]) -> None:
    pdir = tmp_path / "state" / "patches" / "by_patch_id" / patch_id
    pdir.mkdir(parents=True)
    _write_json(pdir / "PATCH_SPEC_APPROVED.json", {
        "patch_id": patch_id,
        "problem_statement": "x",
        "intended_outcome": "y",
        "constraints": {
            "allowed_paths": ["calc.py"],
            "forbidden_paths": [],
            "max_files_changed": 5,
            "max_lines_added": 200,
            "max_lines_deleted": 200,
            "required_test_commands": commands,
        },
        "acceptance_criteria": [],
        "approved_at": "2025-01-01T00:00:00Z",
    })
    workspace = tmp_path / "ws" / patch_id
    workspace.mkdir(parents=True)
    _write_json(pdir / "PATCH_TRANSACTION.json", {
        "patch_id": patch_id,
        "workspace_path": str(workspace),
        "snapshot_path": str(tmp_path / "snap" / patch_id),
        "snapshot_id": patch_id,
        "branch_name": "x",
        "started_at": "2025-01-01T00:00:00Z",
    })


class TestRunRequiredTests:
    def test_returns_pass_when_all_commands_succeed(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_test_check_patch(tmp_path, "patch-0050", ["pytest tests/"])
        monkeypatch.setattr("app.verify.test_checks.run_command", lambda cmd, cwd: (0, "1 passed", ""))
        from app.verify.test_checks import run_required_tests
        result = run_required_tests("patch-0050")
        assert result["status"] == "pass"
        assert len(result["results"]) == 1
        assert result["results"][0]["exit_code"] == 0

    def test_returns_fail_when_any_command_fails(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_test_check_patch(tmp_path, "patch-0051", ["pytest tests/", "mypy src/"])
        call_count = [0]
        def fake_run(cmd, cwd):
            call_count[0] += 1
            # First command passes, second fails
            return (0, "ok", "") if call_count[0] == 1 else (1, "", "type error")
        monkeypatch.setattr("app.verify.test_checks.run_command", fake_run)
        from app.verify.test_checks import run_required_tests
        result = run_required_tests("patch-0051")
        assert result["status"] == "fail"
        assert len(result["results"]) == 2

    def test_all_commands_are_run_even_when_one_fails(self, monkeypatch, tmp_path):
        """Unlike scope checks, test runner does NOT short-circuit on first failure."""
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_test_check_patch(tmp_path, "patch-0052", ["cmd1", "cmd2", "cmd3"])
        ran = []
        def fake_run(cmd, cwd):
            ran.append(cmd)
            return (1, "", "fail")
        monkeypatch.setattr("app.verify.test_checks.run_command", fake_run)
        from app.verify.test_checks import run_required_tests
        run_required_tests("patch-0052")
        assert len(ran) == 3

    def test_returns_pass_with_no_required_tests(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_test_check_patch(tmp_path, "patch-0053", [])
        from app.verify.test_checks import run_required_tests
        result = run_required_tests("patch-0053")
        assert result["status"] == "pass"
        assert result["results"] == []

    def test_result_includes_stdout_and_stderr(self, monkeypatch, tmp_path):
        import app.storage.json_store as store
        monkeypatch.setattr(store, "ROOT", tmp_path)
        _setup_test_check_patch(tmp_path, "patch-0054", ["pytest"])
        monkeypatch.setattr(
            "app.verify.test_checks.run_command",
            lambda cmd, cwd: (1, "FAIL 1", "error detail"),
        )
        from app.verify.test_checks import run_required_tests
        result = run_required_tests("patch-0054")
        assert result["results"][0]["stdout"] == "FAIL 1"
        assert result["results"][0]["stderr"] == "error detail"


# ══════════════════════════════════════════════════════
#  http_post_json retry logic
# ══════════════════════════════════════════════════════

class TestHttpPostJson:
    def _make_http_error(self, code: int, body: bytes = b"err") -> "urllib.error.HTTPError":
        import io
        import urllib.error
        return urllib.error.HTTPError(
            url="http://example.com",
            code=code,
            msg=f"HTTP {code}",
            hdrs={},  # type: ignore[arg-type]
            fp=io.BytesIO(body),
        )

    def test_returns_parsed_json_on_success(self):
        response_data = {"choices": [{"message": {"content": "hi"}}]}
        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps(response_data).encode()
        mock_resp.__enter__ = lambda s: s
        mock_resp.__exit__ = MagicMock(return_value=False)
        with patch("urllib.request.urlopen", return_value=mock_resp):
            from app.providers.utils import http_post_json
            result = http_post_json("http://x.com", {}, {})
        assert result == response_data

    def test_retries_on_5xx(self):
        import io, urllib.error
        call_count = [0]
        response_data = {"ok": True}
        ok_resp = MagicMock()
        ok_resp.read.return_value = json.dumps(response_data).encode()
        ok_resp.__enter__ = lambda s: s
        ok_resp.__exit__ = MagicMock(return_value=False)
        def side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] < 2:
                raise urllib.error.HTTPError("u", 503, "unavail", {}, io.BytesIO(b"retry"))  # type: ignore
            return ok_resp
        with patch("urllib.request.urlopen", side_effect=side_effect):
            with patch("time.sleep"):  # don't actually sleep
                from app.providers import utils as pu
                import importlib; importlib.reload(pu)
                result = pu.http_post_json("http://x.com", {}, {}, retries=2)
        assert result == response_data
        assert call_count[0] == 2

    def test_does_not_retry_on_4xx(self):
        import io, urllib.error
        call_count = [0]
        def side_effect(*args, **kwargs):
            call_count[0] += 1
            raise urllib.error.HTTPError("u", 401, "unauthorized", {}, io.BytesIO(b"auth fail"))  # type: ignore
        with patch("urllib.request.urlopen", side_effect=side_effect):
            with patch("time.sleep") as mock_sleep:
                from app.providers import utils as pu
                import importlib; importlib.reload(pu)
                with pytest.raises(ProviderResponseError, match="HTTP 401"):
                    pu.http_post_json("http://x.com", {}, {}, retries=2)
        # No sleep = no retry attempted
        mock_sleep.assert_not_called()
        assert call_count[0] == 1

    def test_raises_provider_error_after_exhausting_retries(self):
        import io, urllib.error
        def side_effect(*args, **kwargs):
            raise urllib.error.HTTPError("u", 503, "unavail", {}, io.BytesIO(b"retry"))  # type: ignore
        with patch("urllib.request.urlopen", side_effect=side_effect):
            with patch("time.sleep"):
                from app.providers import utils as pu
                import importlib; importlib.reload(pu)
                with pytest.raises(ProviderResponseError):
                    pu.http_post_json("http://x.com", {}, {}, retries=2)

    def test_retries_on_network_error(self):
        call_count = [0]
        response_data = {"ok": True}
        ok_resp = MagicMock()
        ok_resp.read.return_value = json.dumps(response_data).encode()
        ok_resp.__enter__ = lambda s: s
        ok_resp.__exit__ = MagicMock(return_value=False)
        def side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] < 2:
                raise ConnectionError("network blip")
            return ok_resp
        with patch("urllib.request.urlopen", side_effect=side_effect):
            with patch("time.sleep"):
                from app.providers import utils as pu
                import importlib; importlib.reload(pu)
                result = pu.http_post_json("http://x.com", {}, {}, retries=2)
        assert result == response_data
