import json
from pathlib import Path


def test_schema_files_exist():
    root = Path(__file__).resolve().parents[1] / "configs" / "schemas"
    required = [
        "hot_analysis.schema.json",
        "novelty_analysis.schema.json",
        "critique.schema.json",
        "revision_patch.schema.json",
        "final_report.schema.json",
    ]
    for name in required:
        p = root / name
        assert p.exists(), f"missing schema: {name}"
        json.loads(p.read_text(encoding="utf-8"))
