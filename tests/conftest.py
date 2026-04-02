"""
conftest.py — shared pytest configuration for PatchClaw tests.

Tests monkeypatch app.storage.json_store.ROOT and occasionally reload specific
modules (for example app.web) explicitly inside the test body. That is enough
for state-path isolation.

We intentionally avoid aggressive sys.modules eviction here because it can
change exception-class identity between the code under test and pytest.raises(),
which in turn produces false negatives in otherwise-correct tests.
"""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _isolate_app_modules():
    yield
