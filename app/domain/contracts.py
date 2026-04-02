from __future__ import annotations

import json
from pathlib import Path

from jsonschema import validate, ValidationError


SCHEMA_DIR = Path(__file__).resolve().parents[2] / "schemas"

# Maps JSON artifact filenames to their schema paths (relative to SCHEMA_DIR).
# Only files listed here are validated on write; others pass through silently.
_SCHEMA_MAP: dict[str, str] = {
    "PATCH_REQUEST.json":      "patch/PATCH_REQUEST.schema.json",
    "PATCH_STATE.json":        "patch/PATCH_STATE.schema.json",
    "PATCH_SPEC_DRAFT.json":   "patch/PATCH_SPEC_DRAFT.schema.json",
    "PATCH_SPEC_APPROVED.json": "patch/PATCH_SPEC_APPROVED.schema.json",
    "PATCH_PLAN.json":         "patch/PATCH_PLAN.schema.json",
    "PATCH_TRANSACTION.json":  "patch/PATCH_TRANSACTION.schema.json",
    "PATCH_RESULT.json":       "patch/PATCH_RESULT.schema.json",
    "REVIEW_DECISION.json":    "review/REVIEW_DECISION.schema.json",
}


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Validate against schema if one is registered for this filename.
    schema_rel = _SCHEMA_MAP.get(path.name)
    if schema_rel:
        validate_against_schema(data, schema_rel)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def validate_against_schema(data: dict, schema_rel_path: str) -> None:
    schema_path = SCHEMA_DIR / schema_rel_path
    if not schema_path.exists():
        return  # Schema file missing — skip rather than crash
    schema = load_json(schema_path)
    try:
        validate(instance=data, schema=schema)
    except ValidationError as e:
        raise ValueError(
            f"Schema validation failed for '{schema_rel_path}': {e.message} "
            f"(path: {' -> '.join(str(p) for p in e.absolute_path)})"
        ) from e
