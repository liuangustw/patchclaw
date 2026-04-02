# PatchClaw

PatchClaw is a small, governed patch runner for safe bug fixing.

This repo is intentionally **not** a full autonomous platform.
It is a stable local tool that helps you:

- intake a bug report
- distill it into a patch draft
- require explicit approval
- lock patch scope
- create an isolated workspace snapshot
- apply a manual diff safely
- verify scope and tests
- finalize or roll back

## Why this version exists

You said you do **not** want a giant platform.
You want something that can run, stay understandable, and let you fix bugs with peace of mind.

So this v1 keeps the hard parts:

- strict lifecycle state machine
- explicit human approval gate
- file/path scope constraints
- queue + locks
- rollback-first execution
- inspectable JSON artifacts

And it avoids the risky parts for now:

- no distributed workers
- no autonomous code-writing LLM required
- no hidden background magic

## Quickstart

```bash
pip install -e .
cp .env.example .env
```

Refresh project graph:

```bash
patchclaw project refresh
```

Create a patch request from a bug note:

```bash
patchclaw intake feedback --title "Fix checkout total rounding" --summary "Checkout total rounds incorrectly when coupon is applied."
```

Distill a draft spec:

```bash
patchclaw distill run --patch-id patch-0001
```

Approve with hard constraints:

```bash
patchclaw review approve   --patch-id patch-0001   --allowed-path src/payments/checkout.py   --allowed-path tests/payments/test_checkout.py   --required-test "pytest tests/payments/test_checkout.py"
```

Build a patch plan and enqueue it:

```bash
patchclaw plan build --patch-id patch-0001
patchclaw queue enqueue --patch-id patch-0001
patchclaw queue run-once
```

Inspect the workspace path:

```bash
patchclaw patch inspect --patch-id patch-0001
```

Apply a local unified diff into the isolated workspace:

```bash
patchclaw patch apply-diff --patch-id patch-0001 --diff-file /path/to/fix.diff
```

Run verification:

```bash
patchclaw verify run --patch-id patch-0001
```

Finalize if verification passes:

```bash
patchclaw patch finalize --patch-id patch-0001
```

Roll back if anything smells wrong:

```bash
patchclaw patch rollback --patch-id patch-0001
```

## Core artifacts per patch

Each patch gets its own dossier under:

```text
state/patches/by_patch_id/<patch_id>/
```

Typical files:

- PATCH_REQUEST.json
- PATCH_STATE.json
- PATCH_SPEC_DRAFT.json
- REVIEW_DECISION.json
- PATCH_SPEC_APPROVED.json
- PATCH_PLAN.json
- PATCH_TRANSACTION.json
- PATCH_RESULT.json
- artifacts/
  - diffs/
  - logs/

## Safety model

PatchClaw only lets a patch progress if:

1. lifecycle transition is valid
2. human approval exists
3. approved constraints exist
4. path locks can be acquired
5. changed files stay inside approved scope
6. required tests pass
7. you explicitly finalize

## Running tests

```bash
pip install -e ".[dev]"
pytest -q
```

The test suite covers:

- State machine transitions and guard rails (`test_transitions.py`, `test_lifecycle.py`)
- Scope enforcement: allowed/forbidden paths, line limits (`test_scope_checks.py`)
- Rollback and snapshot restoration (`test_rollback.py`)
- All three LLM providers with mocked HTTP (`test_providers.py`)
- Lock acquire/release and conflict detection (`test_locks.py`)
- Issue distiller: LLM path and graceful fallback (`test_distiller.py`)

No real API calls or file system mutations outside `tmp_path` are made during tests.

## Current limitation

This repo gives you a **safe patch pipeline**, not a magical autonomous engineer.
That is intentional.

If you want, you can later swap in an LLM-based builder inside `app/execution/apply_patch.py`.
But the governance layer is already in place now.

## Simple web UI

This repo now includes a very small local web UI so engineers can:

- submit bug reports or change requests in natural language
- inspect the distilled draft JSON
- review and create the approved JSON with hard constraints
- browse the patch dossier without reading files by hand

Run it locally:

```bash
uvicorn app.web:app --reload
```

Then open:

```text
http://127.0.0.1:8000
```

The UI is intentionally simple.
It is not a full dashboard.
It exists to solve one practical problem: make the review boundary visible and easy to use.


## Patch application model

As of this version, `patchclaw patch apply-diff` and the web UI upload step do more than attach a diff file. PatchClaw now:

1. copies the uploaded diff into the reserved workspace
2. runs `git apply --check`
3. runs `git apply` inside the workspace
4. captures the actual workspace diff with `git diff --binary HEAD`
5. verifies scope and test results against the real git state

That means verification is now based on actual repository changes in the workspace, not just on the uploaded patch text.


## Natural language -> diff generation

After a patch is approved and reserved, PatchClaw can generate a minimal unified diff from the approved JSON contract.

Environment variables (see `.env.example` for the full list):

| Provider  | Key env var                 | Fallback chain                                           |
|-----------|-----------------------------|----------------------------------------------------------|
| OpenAI    | `PATCHCLAW_OPENAI_API_KEY`  | → `PATCHCLAW_LLM_API_KEY` → `OPENAI_API_KEY`            |
| Anthropic | `PATCHCLAW_ANTHROPIC_API_KEY` | → `ANTHROPIC_API_KEY`                                  |
| Gemini    | `PATCHCLAW_GEMINI_API_KEY`  | → `PATCHCLAW_LLM_API_KEY` → `GEMINI_API_KEY`            |

Set `PATCHCLAW_LLM_PROVIDER` to `openai`, `anthropic`, or `gemini`.
Set `PATCHCLAW_LLM_MODEL` to override the default model for your chosen provider.

CLI:
```bash
patchclaw builder generate-diff --patch-id patch-0001 --extra-instructions "Fix only calc.py and keep the patch minimal"
```

UI:
- open the patch detail page
- click `Reserve 這個 patch`
- fill in `Builder extra instructions`
- click `根據 approved JSON 自動產生並套用 diff`
