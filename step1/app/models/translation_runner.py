from __future__ import annotations


class TranslationRunner:
    def __init__(self, model_name: str = "") -> None:
        self.model_name = model_name

    def translate_to_zh(self, text: str, src_lang: str = "eng_Latn") -> str:
        value = (text or "").strip()
        return value