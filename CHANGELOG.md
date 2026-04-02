# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [v0.1.0-baseline-ready] - 2026-04-01

### Added
- Added structured patch lifecycle foundation for PatchClaw.
- Added PatchState-driven transition model with explicit terminal states.
- Added PatchTransaction support for:
  - `snapshot_path`
  - `attached_diff_path`
  - `applied_diff_path`
  - `generated_diff_path`
  - `builder_mode`
  - `changed_files`
  - `numstat`
- Added provider enum support via `LLMProviderName`.
- Added minimal workspace cleanup support through `cleanup_patch(patch_id)`.
- Added CLI support for patch cleanup.
- Added audit event for cleanup operations (`PATCH_CLEANED`).
- Added tests for provider normalization and cleanup flows.

### Changed
- Standardized state transition handling to use the state machine consistently.
- Standardized rollback flow to go through `advance_patch_state(...)` instead of mutating patch state directly.
- Standardized workspace and snapshot path derivation around `store.ROOT`.
- Standardized provider selection to use normalized enum-based routing.
- Standardized path matching semantics in scope checks.
- Standardized transaction/model/schema alignment.
- Improved web route error handling for patch approval, distillation, planning, enqueue, verify, finalize, and rollback flows.
- Improved lock handling by normalizing repository paths before comparison.
- Improved test runner output structure with explicit `all_passed`.

### Fixed
- Fixed race condition where a patch could become `RESERVED` before workspace creation succeeded.
- Fixed repeated approval of an already approved patch causing invalid transition / HTTP 500.
- Fixed rollback state inconsistency caused by bypassing the transition system.
- Fixed apply failure handling so patch state now best-effort converges to `FAILED`.
- Fixed storage and import consistency issues that caused stale module references and path mismatches under test isolation.
- Fixed provider error message consistency, especially for missing API key cases.
- Fixed duplicate `BUILD_REQUEST.json` writes by keeping a single canonical artifact.
- Fixed route-layer uncaught business exceptions leaking as raw FastAPI 500 errors.
- Fixed monkeypatch instability in verification modules by aligning command runner import style.

### Internal
- Reduced magic-string usage by aligning transitions with enum values.
- Improved baseline compatibility between runtime JSON artifacts and Pydantic models.
- Strengthened auditability of failure and cleanup paths.
- Expanded automated test coverage to 111 passing tests.

### Notes
- This release is intended as the first stable baseline for PatchClaw.
- Lock-state enforcement remains intentionally lightweight and is deferred to a future refinement release.
