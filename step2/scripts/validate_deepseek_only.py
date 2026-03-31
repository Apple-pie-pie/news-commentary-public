from __future__ import annotations

import sys
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agent_pipeline.agent_d import run_agent_d
from app.common.settings import load_settings


def _load_style_refs(root: Path) -> str:
    raw_paths = os.getenv("PIPELINE_D_STYLE_MD_PATHS", "").strip()
    default_paths = [
        "samples/超42亿，跑了！.txt",
        "samples/大模型：超人智能诞生，迈向硅基文明.txt",
        "samples/美伊战争：进展、影响和展望.txt",
        "samples/直线拉升！“涨停潮”来了！.txt",
        "samples/致命返航：伊朗“德纳”号遭美国深海猎杀.txt",
    ]
    paths = [x.strip() for x in raw_paths.split(",") if x.strip()] if raw_paths else list(default_paths)

    if not raw_paths:
        resolved_default = []
        for p in paths:
            fp = Path(p)
            if not fp.is_absolute():
                fp = (root / p).resolve()
            if fp.exists() and fp.is_file():
                resolved_default.append(p)
        if not resolved_default:
            sample_dir = (root / "samples").resolve()
            auto_files = []
            if sample_dir.exists() and sample_dir.is_dir():
                auto_files.extend(sorted([x for x in sample_dir.glob("*.txt") if x.is_file()]))
                auto_files.extend(sorted([x for x in sample_dir.glob("*.md") if x.is_file()]))
            paths = [str(x) for x in auto_files[:5]]
    blocks: list[str] = []
    per_file_limit = int(os.getenv("PIPELINE_D_STYLE_PER_FILE_MAX_CHARS", "6000"))
    total_limit = int(os.getenv("PIPELINE_D_STYLE_TOTAL_MAX_CHARS", "30000"))

    for p in paths:
        fp = Path(p)
        if not fp.is_absolute():
            fp = (root / p).resolve()
        if fp.exists() and fp.is_file():
            text = fp.read_text(encoding='utf-8', errors='ignore')
            blocks.append(f"## Style Sample: {fp.name}\n\n{text[:per_file_limit]}")
            if sum(len(x) for x in blocks) >= total_limit:
                break
    return "\n\n".join(blocks)[:total_limit]


def main() -> None:
    settings = load_settings(ROOT)

    if not (settings.models.deepseek_api_key or "").strip():
        raise RuntimeError("missing DeepSeek API key: set configs/models.yaml agent_d.api_key or DEEPSEEK_API_KEY")

    sample_input = (
        "# Synthesis Input (Chinese)\n\n"
        "- 主题: 中东冲突导致油运风险与保险溢价上行\n"
        "- 重点: 对航运、能源、化肥和航空资产的连锁影响\n"
        "- 风险: 冲突降温、政策干预、供应修复\n"
    )

    article = run_agent_d(
        deepseek_api_base=settings.models.deepseek_api_base,
        deepseek_api_key=settings.models.deepseek_api_key,
        model_name=settings.models.agent_d,
        temperature=settings.models.temp_d,
        prompt_path=ROOT / "configs" / "prompts" / "agent_d.md",
        synthesis_input_zh=sample_input,
        run_date="2026-03-13",
        style_reference_zh=_load_style_refs(ROOT),
    )

    out_path = ROOT / "outputs" / "deepseek_validation.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(article, encoding="utf-8")

    print("deepseek_validation=ok")
    print(f"output={out_path}")


if __name__ == "__main__":
    main()
