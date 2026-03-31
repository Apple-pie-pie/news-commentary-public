from __future__ import annotations

from datetime import datetime, timedelta

from app.services.types import RawItem


class DemoDataService:
    """Build local demo items so pipeline can run without external dependencies."""

    def build(self, window_end: datetime, switches: dict) -> list[RawItem]:
        base_time = window_end - timedelta(hours=3)
        items: list[RawItem] = []

        if switches.get("cctv_enabled", True):
            items.append(
                RawItem(
                    source_name="cctv",
                    source_doc_id="demo-cctv-001",
                    source_url="https://example.invalid/cctv/demo-001",
                    title_original="示例：国内政策新闻",
                    body_original="这是用于离线演示的央视示例正文。用于验证三桶与报告流程。",
                    summary_original="央视示例摘要",
                    publish_time=base_time,
                    language_code="zh-cn",
                )
            )

        if switches.get("xinhua_enabled", True):
            items.append(
                RawItem(
                    source_name="xinhua",
                    source_doc_id="demo-xinhua-001",
                    source_url="https://example.invalid/xinhua/demo-001",
                    title_original="示例：国内经济新闻",
                    body_original="这是用于离线演示的新华示例正文。",
                    summary_original="新华示例摘要",
                    publish_time=base_time + timedelta(minutes=10),
                    language_code="zh-cn",
                )
            )

        if switches.get("guardian_enabled", True):
            items.append(
                RawItem(
                    source_name="guardian",
                    source_doc_id="demo-guardian-001",
                    source_url="https://example.invalid/guardian/demo-001",
                    title_original="Demo: International market update",
                    body_original="This is an offline Guardian demo article used for translation and ranking tests.",
                    summary_original="Guardian demo summary",
                    publish_time=base_time + timedelta(minutes=20),
                    language_code="en",
                )
            )

        if switches.get("outlook_enabled", True):
            items.append(
                RawItem(
                    source_name="outlook",
                    source_doc_id="demo-outlook-001",
                    source_url="",
                    title_original="Demo mail subject",
                    body_original="Offline Outlook message content for MAIL_SUBS bucket testing.",
                    summary_original="Outlook demo",
                    publish_time=base_time + timedelta(minutes=30),
                    language_code="en",
                )
            )

        if switches.get("substack_enabled", True):
            items.append(
                RawItem(
                    source_name="substack",
                    source_doc_id="demo-substack-001",
                    source_url="https://example.invalid/substack/demo-001",
                    title_original="Demo Substack post",
                    body_original="Offline Substack article body for pipeline dry run.",
                    summary_original="Substack demo",
                    publish_time=base_time + timedelta(minutes=40),
                    language_code="en",
                )
            )

        return items
