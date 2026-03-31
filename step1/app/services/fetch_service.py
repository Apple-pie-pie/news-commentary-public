from __future__ import annotations

from datetime import datetime

from app.adapters.tushare_adapter import TushareAdapter
from app.services.demo_data_service import DemoDataService
from app.services.types import RawItem


class FetchService:
    def __init__(self) -> None:
        self.adapters = [TushareAdapter()]
        self.demo_data_service = DemoDataService()

    def run(
        self,
        window_start: datetime,
        window_end: datetime,
        sources: dict,
        switches: dict,
        dry_run_only: bool = True,
    ) -> list[RawItem]:
        if dry_run_only:
            return self.demo_data_service.build(window_end=window_end, switches=switches)

        items: list[RawItem] = []
        if not switches.get("tushare_enabled", True):
            print("[抓取] tushare_enabled=false，跳过抓取")
            return items

        for adapter in self.adapters:
            enabled_key = f"{adapter.source_name}_enabled"
            if not switches.get(enabled_key, True):
                continue
            try:
                items.extend(adapter.fetch(window_start, window_end, sources))
            except Exception as e:
                print(f"[抓取] 数据源 {adapter.source_name} 失败: {e}")
                continue
        return items
