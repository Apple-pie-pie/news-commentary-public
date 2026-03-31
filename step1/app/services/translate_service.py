from __future__ import annotations

from tqdm import tqdm

from app.models.translation_runner import TranslationRunner


class TranslateService:
    def __init__(self, model_path: str = "") -> None:
        # model_path can be either local path or HF model id.
        model_name = model_path or "facebook/nllb-200-distilled-600M"
        self.runner = TranslationRunner(model_name=model_name)

    @staticmethod
    def _map_lang_code(lang: str) -> str:
        lc = (lang or "").lower()
        if lc.startswith("en"):
            return "eng_Latn"
        if lc.startswith("zh"):
            return "zho_Hans"
        if lc.startswith("ja"):
            return "jpn_Jpan"
        if lc.startswith("ko"):
            return "kor_Hang"
        return "eng_Latn"

    def run(self, items: list[dict]) -> list[dict]:
        print(f"\n[翻译] 开始翻译，共 {len(items)} 条...")
        skipped_zh = 0
        translated = 0
        for idx, item in enumerate(tqdm(items, desc="  翻译中", unit="条"), start=1):
            lang = item.get("language_code", "unknown")
            if lang.startswith("zh"):
                item["title_zh_cn"] = item.get("title_original", "")
                item["analysis_text_zh"] = item.get("analysis_text_zh", "")
                skipped_zh += 1
                continue
            src_lang = self._map_lang_code(lang)
            item["title_zh_cn"] = self.runner.translate_to_zh(item.get("title_original", ""), src_lang=src_lang)
            item["analysis_text_zh"] = self.runner.translate_to_zh(
                item.get("analysis_text_zh", ""), src_lang=src_lang
            )
            translated += 1
        print(f"[翻译] 完成：翻译 {translated} 条，跳过中文 {skipped_zh} 条")
        return items
