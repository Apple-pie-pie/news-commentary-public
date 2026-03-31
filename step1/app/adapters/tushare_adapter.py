from __future__ import annotations

from datetime import datetime, timedelta
import math
import re
from tqdm import tqdm

from app.services.types import RawItem


class TushareAdapter:
    source_name = "tushare"

    @staticmethod
    def _as_text(value: object) -> str:
        if value is None:
            return ""
        if isinstance(value, float) and math.isnan(value):
            return ""
        text = str(value).strip()
        if text.lower() == "nan":
            return ""
        return text

    @staticmethod
    def _to_dt(value: object) -> datetime | None:
        if hasattr(value, "to_pydatetime"):
            try:
                dt = value.to_pydatetime()
                if isinstance(dt, datetime):
                    return dt.replace(tzinfo=None)
            except Exception:
                pass
        text = TushareAdapter._as_text(value)
        if not text:
            return None
        # Normalize common variants:
        # - 2026-03-10T13:20:30.123456789
        # - 2026-03-10T13:20:30
        # - 20260310 13:20:30 / 20260310132030
        text = text.replace("T", " ")
        # Trim timezone marker for naive local comparison.
        text = text.replace("Z", "")
        text = re.sub(r"[+-]\d{2}:?\d{2}$", "", text).strip()
        # Clamp nanoseconds to microseconds for datetime.strptime/fromisoformat compatibility.
        text = re.sub(r"\.(\d{6})\d+", r".\1", text)
        for fmt in (
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M:%S.%f",
            "%Y-%m-%d %H:%M",
            "%Y/%m/%d %H:%M:%S",
            "%Y/%m/%d %H:%M",
            "%Y%m%d %H:%M:%S",
            "%Y%m%d%H%M%S",
        ):
            try:
                return datetime.strptime(text, fmt)
            except Exception:
                continue
        # Handle ISO-like values such as '2026-03-10T13:20:30' or with offset.
        try:
            iso_text = text.replace("Z", "+00:00")
            dt = datetime.fromisoformat(iso_text)
            return dt.replace(tzinfo=None)
        except Exception:
            return None

    @staticmethod
    def _render_raw_html(src: str, title: str, content: str, dt: str, channels: str) -> str:
        # Keep an HTML snapshot for storage/upload even when source has no original URL.
        return (
            "<html><head><meta charset='utf-8'><title>"
            + title
            + "</title></head><body>"
            + f"<h1>{title}</h1>"
            + f"<p><b>source:</b> {src}</p>"
            + f"<p><b>datetime:</b> {dt}</p>"
            + f"<p><b>channels:</b> {channels}</p>"
            + f"<article>{content}</article>"
            + "</body></html>"
        )

    def fetch(self, window_start: datetime, window_end: datetime, sources: dict) -> list[RawItem]:
        import os

        try:
            import tushare as ts
        except ImportError:
            print("[Tushare] tushare 未安装，跳过抓取")
            return []

        tushare_cfg = sources.get("tushare", {})
        token = (os.getenv("TUSHARE_TOKEN") or tushare_cfg.get("token") or "").strip()
        max_items = int(tushare_cfg.get("max_items", 0) or 0)
        min_title_len = int(tushare_cfg.get("min_title_len", 0) or 0)
        min_content_len = int(tushare_cfg.get("min_content_len", 0) or 0)
        slice_minutes = int(tushare_cfg.get("slice_minutes", 60) or 60)
        use_tqdm = bool(tushare_cfg.get("use_tqdm", True))
        verbose = bool(tushare_cfg.get("verbose", False))
        if slice_minutes <= 0:
            slice_minutes = 60
        if not token:
            print("[Tushare] token 为空，跳过抓取")
            return []

        try:
            ts.set_token(token)
            pro = ts.pro_api()
        except Exception as e:
            print(f"[Tushare] 初始化失败: {e}")
            return []

        out: list[RawItem] = []
        # 财经新闻源优先级列表（可由配置覆盖）
        default_sources = [
            "cls",  # 财联社
            "yicai",  # 第一财经
            "sina",  # 新浪财经
            "wallstreetcn",  # 华尔街见闻
            "eastmoney",  # 东方财富
            "jinrongjie",  # 金融界
        ]
        cfg_sources = tushare_cfg.get("news_sources")
        if isinstance(cfg_sources, str):
            news_sources = [cfg_sources.strip()] if cfg_sources.strip() else default_sources
        elif isinstance(cfg_sources, list) and cfg_sources:
            news_sources = [str(x).strip() for x in cfg_sources if str(x).strip()]
            if not news_sources:
                news_sources = default_sources
        else:
            news_sources = default_sources

        # Tushare API 要求 'YYYY-MM-DD HH:MM:SS' 格式
        start_str = window_start.strftime("%Y-%m-%d %H:%M:%S")
        end_str = window_end.strftime("%Y-%m-%d %H:%M:%S")
        
        print(f"\n[Tushare] 开始抓取财经新闻...")
        print(f"  时间范围: {start_str} ~ {end_str}")
        print(f"  数据源列表: {', '.join(news_sources)}")
        if max_items > 0:
            print(f"  采集上限: {max_items} 条")
        else:
            print("  采集上限: 无限制")

        dropped_outside_window = 0
        kept_with_time = 0
        dropped_parse_fail = 0
        dropped_duplicate = 0
        dropped_too_short = 0
        dropped_row_error = 0
        min_publish_time: datetime | None = None
        max_publish_time: datetime | None = None

        seen_ids: set[str] = set()

        for src in news_sources:
            if max_items > 0 and len(out) >= max_items:
                break
            src_count = 0
            cursor_end = window_end
            slice_idx = 0
            total_slices = max(1, int(((window_end - window_start).total_seconds() + (slice_minutes * 60 - 1)) // (slice_minutes * 60)))
            slice_iter = range(total_slices)
            if use_tqdm:
                slice_iter = tqdm(slice_iter, desc=f"  [{src}] 分片抓取", unit="片")

            for _ in slice_iter:
                if cursor_end <= window_start:
                    break
                slice_idx += 1
                slice_start = max(window_start, cursor_end - timedelta(minutes=slice_minutes))
                if max_items > 0 and len(out) >= max_items:
                    break

                slice_start_str = slice_start.strftime("%Y-%m-%d %H:%M:%S")
                slice_end_str = cursor_end.strftime("%Y-%m-%d %H:%M:%S")
                try:
                    if verbose:
                        print(f"\n  [{src}] 分片 {slice_idx} 查询: {slice_start_str} ~ {slice_end_str}")
                    df = pro.news(src=src, start_date=slice_start_str, end_date=slice_end_str)
                except Exception as e:
                    print(f"  [{src}] 查询失败: {e}")
                    cursor_end = slice_start - timedelta(seconds=1)
                    continue

                if df is None or df.empty:
                    if verbose:
                        print(f"  [{src}] 分片 {slice_idx} 无数据")
                    cursor_end = slice_start - timedelta(seconds=1)
                    continue

                if verbose or (slice_idx % 10 == 0):
                    print(f"  [{src}] 分片 {slice_idx}: 原始 {len(df)} 条")
                if verbose:
                    try:
                        sample_dt = [self._as_text(x) for x in df.get("datetime", []).head(3)]
                        if sample_dt:
                            print(f"  [{src}] 分片 {slice_idx} 时间样例: {sample_dt}")
                    except Exception:
                        pass
                if len(df) >= 1500:
                    print(f"  [{src}] 警告: 当前分片触及1500上限，建议减小 slice_minutes 以避免截断")

                row_iter = df.iterrows()
                if use_tqdm:
                    row_iter = tqdm(df.iterrows(), total=len(df), desc=f"    [{src}] 分片{slice_idx}解析", unit="条", leave=False)

                for _, row in row_iter:
                    if max_items > 0 and len(out) >= max_items:
                        break
                    try:
                        title = self._as_text(row.get("title"))
                        content = self._as_text(row.get("content"))
                        datetime_str = self._as_text(row.get("datetime"))
                        channels = self._as_text(row.get("channels"))

                        # Some Sina rows may have empty title; fallback to content head.
                        if not title and content:
                            title = content[:30]
                        if not content and title:
                            content = title

                        if len(title) < min_title_len:
                            dropped_too_short += 1
                            continue
                        if len(content) < min_content_len:
                            dropped_too_short += 1
                            continue
                        if not content:
                            content = title

                        publish_time = self._to_dt(datetime_str)
                        if publish_time is None:
                            dropped_parse_fail += 1
                            continue

                        # 强约束：仅保留窗口内数据。
                        if publish_time < window_start or publish_time >= window_end:
                            dropped_outside_window += 1
                            continue

                        # 使用 src + datetime + title hash key 避免重复页无限循环。
                        doc_id = f"{src}_{datetime_str}_{abs(hash(title)) % 1000000}"
                        if doc_id in seen_ids:
                            dropped_duplicate += 1
                            continue
                        seen_ids.add(doc_id)

                        kept_with_time += 1
                        if min_publish_time is None or publish_time < min_publish_time:
                            min_publish_time = publish_time
                        if max_publish_time is None or publish_time > max_publish_time:
                            max_publish_time = publish_time

                        raw_html = self._render_raw_html(
                            src=src,
                            title=title,
                            content=content,
                            dt=datetime_str,
                            channels=channels,
                        )

                        out.append(
                            RawItem(
                                source_name=self.source_name,
                                source_doc_id=doc_id,
                                source_url=f"tushare://{src}/{datetime_str}",
                                title_original=title,
                                body_original=content,
                                summary_original=content[:180],
                                publish_time=publish_time,
                                language_code="zh-cn",
                                raw_html=raw_html,
                            )
                        )
                        src_count += 1
                        if verbose and (not use_tqdm) and (src_count % 500 == 0):
                            print(f"    [{src}] 已保留 {src_count} 条")
                    except Exception as row_err:
                        dropped_row_error += 1
                        if verbose:
                            print(f"    [跳过] 单条数据解析失败: {row_err}")
                        continue

                # Non-overlapping slices: always move cursor backward by one second.
                cursor_end = slice_start - timedelta(seconds=1)
            
            if src_count > 0:
                print(f"  [{src}] 成功采集 {src_count} 条")

        print(f"\n[Tushare] 抓取完成，共 {len(out)} 条新闻\n")
        print("[Tushare] 时间戳校验:")
        print(f"  - 窗口内保留: {kept_with_time} 条")
        print(f"  - 超出窗口丢弃: {dropped_outside_window} 条")
        print(f"  - 时间解析失败丢弃: {dropped_parse_fail} 条")
        print(f"  - 重复数据丢弃: {dropped_duplicate} 条")
        print(f"  - 文本过短丢弃: {dropped_too_short} 条")
        print(f"  - 单条解析异常丢弃: {dropped_row_error} 条")
        if min_publish_time and max_publish_time:
            print(f"  - 保留数据时间范围: {min_publish_time} ~ {max_publish_time}")
        else:
            print("  - 保留数据时间范围: 无可用 publish_time")
        return out
