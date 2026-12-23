"""Export the OpenAPI snapshot to ``docs/api/openapi.json``.

Run from ``backend/``::

    uv run python scripts/export_openapi.py

The snapshot is committed so contract changes are reviewable in PRs and can be
diffed by frontend members (M0.5 plan §13.1, PR 3). Regenerate it whenever
routes, tags, schemas or the security scheme change.
"""

from __future__ import annotations

import json
import pathlib
import sys

BACKEND_ROOT = pathlib.Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
OUTPUT_PATH = REPO_ROOT / "docs" / "api" / "openapi.json"

sys.path.insert(0, str(BACKEND_ROOT))


def main() -> None:
    """Write the current OpenAPI schema to ``docs/api/openapi.json``."""
    from app.main import create_app

    schema = create_app().openapi()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"wrote {OUTPUT_PATH} ({len(schema.get('paths', {}))} path(s))")


if __name__ == "__main__":
    main()
