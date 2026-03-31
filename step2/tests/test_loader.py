from pathlib import Path

from app.agent_pipeline.loader import load_latest_report


def test_loader_reads_latest_json(tmp_path: Path):
    reports_dir = tmp_path / "reports"
    reports_dir.mkdir(parents=True)
    sample = {
        "date": "2026-03-11",
        "agent_feed": [
            {
                "article_id": "a1",
                "title": "t",
                "summary": "s",
                "full_text": "body text" * 50,
                "source": "x",
                "category": "macro",
                "cluster_id": "c1",
                "importance_score": 0.9,
                "url": "https://example.com",
                "publish_time": "2026-03-11T08:00:00Z",
            }
        ],
    }
    (reports_dir / "latest.json").write_text(__import__("json").dumps(sample), encoding="utf-8")

    run_date, records = load_latest_report(reports_dir)
    assert run_date == "2026-03-11"
    assert len(records) == 1
    assert records[0].article_id == "a1"
