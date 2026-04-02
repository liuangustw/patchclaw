"""
Tests for the lifecycle state machine: valid transitions, guard rails,
and the full happy-path sequence.
"""
from __future__ import annotations

import pytest

from app.domain.errors import InvalidTransitionError
from app.orchestrator.guards import assert_transition_allowed
from app.orchestrator.transitions import ALLOWED_TRANSITIONS


# ---------------------------------------------------------------------------
# Unit: assert_transition_allowed
# ---------------------------------------------------------------------------

class TestAssertTransitionAllowed:
    def test_valid_transition_does_not_raise(self):
        assert_transition_allowed("RECEIVED", "DISTILLING")

    def test_invalid_transition_raises(self):
        with pytest.raises(InvalidTransitionError):
            assert_transition_allowed("RECEIVED", "COMPLETED")

    def test_unknown_state_raises(self):
        with pytest.raises(InvalidTransitionError):
            assert_transition_allowed("NONEXISTENT", "DISTILLING")

    def test_backwards_jump_raises(self):
        with pytest.raises(InvalidTransitionError):
            assert_transition_allowed("COMPLETED", "RECEIVED")


# ---------------------------------------------------------------------------
# Unit: ALLOWED_TRANSITIONS completeness
# ---------------------------------------------------------------------------

class TestAllowedTransitions:
    """Sanity-check the transition table itself."""

    def test_every_non_terminal_state_has_successors(self):
        terminal = {"COMPLETED", "ROLLED_BACK", "ESCALATED", "CANCELLED"}
        for state, nexts in ALLOWED_TRANSITIONS.items():
            if state not in terminal:
                assert nexts, f"State {state!r} has no successors but is not terminal"

    def test_happy_path_is_reachable(self):
        """Walk the ideal path from RECEIVED to COMPLETED."""
        happy = [
            "RECEIVED",
            "DISTILLING",
            "DRAFT_READY",
            "AWAITING_HUMAN_APPROVAL",
            "APPROVED",
            "PLANNING",
            "QUEUED",
            "RESERVED",
            "EXECUTING",
            "VERIFYING",
            "FINALIZING",
            "COMPLETED",
        ]
        for current, nxt in zip(happy, happy[1:]):
            assert nxt in ALLOWED_TRANSITIONS.get(current, set()), (
                f"Expected {current!r} -> {nxt!r} to be allowed"
            )

    def test_failure_rollback_path(self):
        assert "ROLLED_BACK" in ALLOWED_TRANSITIONS["VERIFYING"]
        assert "ROLLED_BACK" in ALLOWED_TRANSITIONS["FAILED"]

    def test_conflict_recovery_path(self):
        assert "QUEUED" in ALLOWED_TRANSITIONS["CONFLICTED"]
        assert "ESCALATED" in ALLOWED_TRANSITIONS["CONFLICTED"]
        assert "CANCELLED" in ALLOWED_TRANSITIONS["CONFLICTED"]

    def test_all_target_states_are_defined_or_terminal(self):
        """Every state that appears as a target must either be a key or be a known terminal."""
        known = set(ALLOWED_TRANSITIONS.keys()) | {"COMPLETED", "ROLLED_BACK", "ESCALATED", "CANCELLED"}
        for state, nexts in ALLOWED_TRANSITIONS.items():
            for nxt in nexts:
                assert nxt in known, f"Transition target {nxt!r} (from {state!r}) is unknown"
