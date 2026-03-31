from __future__ import annotations

import os
import sys
from datetime import datetime, UTC
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agent_pipeline.agent_d import run_agent_d
from app.agent_pipeline.agent_e import run_agent_e
from app.agent_pipeline.loader import load_latest_report
from app.common.settings import load_settings


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def _find_latest_synthesis_input(root: Path) -> Path | None:
    candidates = list((root / "outputs" / "agent_runs").glob("*/*/synthesis_input_zh.md"))
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_mtime)
    return candidates[-1]


def _build_original_news_reference() -> str:
    settings = load_settings(ROOT)
    _, records = load_latest_report(settings.runtime.reports_dir)
    rows: list[str] = []
    for i, rec in enumerate(records, start=1):
        rows.append(
            "\n".join(
                [
                    f"[{i}] article_id={rec.article_id}",
                    f"title={rec.title}",
                    f"source={rec.source}",
                    f"summary={rec.summary}",
                    "full_text:",
                    str(rec.full_text or ""),
                ]
            )
        )
    return "\n\n".join(rows)


def main() -> None:
    # Stability defaults for standalone D/E tests.
    os.environ.setdefault("PIPELINE_DEEPSEEK_RETRIES", "1000")
    os.environ.setdefault("PIPELINE_DEEPSEEK_CONNECT_TIMEOUT", "30")
    os.environ.setdefault("PIPELINE_DEEPSEEK_READ_TIMEOUT", "300")
    os.environ.setdefault("PIPELINE_DEEPSEEK_RETRY_SLEEP_SECONDS", "1")

    os.environ.setdefault("PIPELINE_D_MAX_TOKENS", "5000")

    os.environ.setdefault("PIPELINE_E_MAX_PROMPT_CHARS", "80000")
    os.environ.setdefault("PIPELINE_E_SOURCE_MAX_CHARS", "40000")
    os.environ.setdefault("PIPELINE_E_CHUNK_CHARS", "1800")
    os.environ.setdefault("PIPELINE_E_MAX_TOKENS", "2800")

    settings = load_settings(ROOT)

    synthesis_path = _find_latest_synthesis_input(ROOT)
    if synthesis_path is None:
        raise RuntimeError("synthesis_input_zh.md not found under outputs/agent_runs/*/*")

    synthesis_input_zh = _read_text(synthesis_path)
    original_news_reference_zh = _build_original_news_reference()

    run_date = datetime.now(UTC).strftime("%Y-%m-%d")
    ts = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    out_dir = ROOT / "outputs" / "d_e_test" / ts
    out_dir.mkdir(parents=True, exist_ok=True)

    draft = run_agent_d(
        deepseek_api_base=settings.models.deepseek_api_base,
        deepseek_api_key=settings.models.deepseek_api_key,
        model_name=settings.models.agent_d,
        temperature=settings.models.temp_d,
        prompt_path=ROOT / "configs" / "prompts" / "agent_d.md",
        synthesis_input_zh=synthesis_input_zh,
        run_date=run_date,
        style_reference_zh="",
    )

    final_checked = run_agent_e(
        deepseek_api_base=settings.models.deepseek_api_base,
        deepseek_api_key=settings.models.deepseek_api_key,
        model_name=settings.models.agent_d,
        temperature=settings.models.temp_d,
        prompt_path=ROOT / "configs" / "prompts" / "agent_e.md",
        draft_article_zh=draft,
        original_news_reference_zh=original_news_reference_zh,
        run_date=run_date,
    )

    (out_dir / "synthesis_input_zh.md").write_text(synthesis_input_zh, encoding="utf-8")
    (out_dir / "agent_e_news_reference_zh.md").write_text(original_news_reference_zh, encoding="utf-8")
    (out_dir / "final_article_draft_zh.md").write_text(draft, encoding="utf-8")
    (out_dir / "final_article_e_checked_zh.md").write_text(final_checked, encoding="utf-8")
    (out_dir / "final_article_zh.md").write_text(final_checked, encoding="utf-8")

    print("d_e_test_status=ok")
    print(f"synthesis_input={synthesis_path}")
    print(f"out_dir={out_dir}")
    print(f"draft={out_dir / 'final_article_draft_zh.md'}")
    print(f"final={out_dir / 'final_article_zh.md'}")


if __name__ == "__main__":
    main()
