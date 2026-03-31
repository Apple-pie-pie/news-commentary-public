from __future__ import annotations

from tqdm import tqdm

from app.models.importance_runner import ImportanceRunner


class ImportanceService:
    def __init__(self, model_name: str = "BAAI/bge-reranker-v2-m3") -> None:
        self.runner = ImportanceRunner(model_name=model_name)

    def run(self, items: list[dict], min_score: int) -> list[dict]:
        print(f"\n[重要性] 开始评估，共 {len(items)} 条（阈值 {min_score}）...")
        skipped_non_web = 0
        passed = 0
        for idx, item in enumerate(tqdm(items, desc="  重要性评估", unit="条"), start=1):
            is_web_item = (
                item.get("source_name") == "tushare"
                or item.get("bucket_type") in {"CN_WEB", "INTL_WEB", "ALL"}
            )
            if not is_web_item:
                item["importance_score"] = 50
                item["importance_level"] = "medium"
                item["importance_pass"] = False
                skipped_non_web += 1
                continue
            result = self.runner.score_importance(item.get("analysis_text_zh", ""))
            item["importance_score"] = int(result.get("importance_score", 50))
            item["importance_level"] = result.get("importance_level", "medium")
            item["importance_reason"] = result.get("reason", "")
            item["importance_pass"] = item["importance_score"] >= min_score
            if item["importance_pass"]:
                passed += 1
        print(
            f"[重要性] 完成：通过 {passed} 条，未通过 {len(items) - skipped_non_web - passed} 条，"
            f"跳过非网络源 {skipped_non_web} 条"
        )
        return items
