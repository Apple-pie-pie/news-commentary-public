from __future__ import annotations

from tqdm import tqdm

from app.models.qwen_runner import QwenRunner
from app.utils.sentence_splitter import split_sentences


class SummaryService:
    def __init__(self, model_path: str = "") -> None:
        self.runner = QwenRunner(model_path=model_path)

    @staticmethod
    def _extractive_fallback(text: str, analysis_text_zh: str) -> str:
        sentences = split_sentences(text)
        if not sentences:
            return analysis_text_zh[:180]
        return " ".join(sentences[:3])[:360]

    def run(self, items: list[dict]) -> list[dict]:
        print(f"\n[摘要] 开始生成摘要，共 {len(items)} 条...")
        fallback_count = 0
        for idx, item in enumerate(tqdm(items, desc="  生成摘要", unit="条"), start=1):
            body = item.get("body_zh_cn") or item.get("analysis_text_zh") or item.get("body_original", "")
            summary = self.runner.summarize_zh(body)
            if not summary:
                summary = self._extractive_fallback(item.get("body_original", ""), item.get("analysis_text_zh", ""))
                fallback_count += 1
            item["digest_text"] = summary
            item["brief_intro"] = summary[:180]
        print(f"[摘要] 完成：共 {len(items)} 条，回退摘要 {fallback_count} 条")
        return items
