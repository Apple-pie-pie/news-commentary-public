from __future__ import annotations

import hashlib


class BGEEmbedder:
    def __init__(self, model_name: str = "", batch_size: int | None = None) -> None:
        self.model_name = model_name
        self.batch_size = batch_size or 32

    @staticmethod
    def _encode_one(text: str) -> list[float]:
        data = hashlib.sha256((text or "").encode("utf-8", errors="ignore")).digest()
        values: list[float] = []
        for idx in range(0, len(data), 4):
            chunk = data[idx : idx + 4]
            if len(chunk) < 4:
                break
            raw = int.from_bytes(chunk, byteorder="big", signed=False)
            values.append((raw / 4294967295.0) * 2.0 - 1.0)
        return values

    def encode(self, texts: list[str]) -> list[list[float]]:
        return [self._encode_one(text) for text in texts]