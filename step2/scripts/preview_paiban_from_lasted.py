from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agent_pipeline.storage import _cos_client, _join_key, DEFAULT_COS_OUTPUT_BUCKET  # noqa: SLF001


def _to_markdown_from_text(text: str) -> str:
    value = (text or "").replace("\r\n", "\n").strip()
    if not value:
        return ""
    parts = [p.strip() for p in value.split("\n\n") if p.strip()]
    return "\n\n".join(parts)


def main() -> None:
    client, _, _, _ = _cos_client()

    bucket = os.getenv("COS_OUTPUT_BUCKET", DEFAULT_COS_OUTPUT_BUCKET).strip() or DEFAULT_COS_OUTPUT_BUCKET
    root_prefix = os.getenv("PIPELINE_COS_ROOT_PREFIX", "").strip().strip("/")

    source_key = _join_key(root_prefix, "lasted/lasted.txt") if root_prefix else "lasted/lasted.txt"

    preview_dir = ROOT / "outputs" / "paiban_preview"
    preview_dir.mkdir(parents=True, exist_ok=True)
    source_txt = preview_dir / "lasted_source.txt"

    client.download_file(Bucket=bucket, Key=source_key, DestFilePath=str(source_txt))
    raw_text = source_txt.read_text(encoding="utf-8", errors="ignore")

    markdown_text = _to_markdown_from_text(raw_text)

    try:
        from mdnice import to_wechat  # type: ignore

        editor_urls = os.getenv("PIPELINE_MDNICE_EDITOR_URLS", "").strip()
        editor_url_arg = None
        if editor_urls:
            urls = [x.strip() for x in editor_urls.split(",") if x.strip()]
            if len(urls) == 1:
                editor_url_arg = urls[0]
            elif len(urls) > 1:
                editor_url_arg = urls

        proxy_server = os.getenv("PIPELINE_MDNICE_PROXY_SERVER", "").strip()
        proxy_arg = {"server": proxy_server} if proxy_server else None

        wait_timeout = int(os.getenv("PIPELINE_MDNICE_WAIT_TIMEOUT", "90"))
        browser_ws_endpoint = os.getenv("PIPELINE_MDNICE_BROWSER_WS_ENDPOINT", "").strip() or None
        browser_token = os.getenv("PIPELINE_MDNICE_BROWSER_TOKEN", "").strip() or None

        html = to_wechat(
            markdown_text,
            theme="purple",
            return_html=True,
            retry_count=0,
            wait_timeout=wait_timeout,
            editor_url=editor_url_arg,
            proxy=proxy_arg,
            browser_ws_endpoint=browser_ws_endpoint,
            browser_token=browser_token,
        )
    except Exception as exc:
        html = (
            "<!-- mdnice format fallback due to error: "
            + str(exc).replace("--", "")
            + " -->\n"
            + markdown_text
        )

    out_html = preview_dir / "lasted_paiban_preview.html"
    out_html.write_text(html, encoding="utf-8")

    print("preview_status=ok")
    print(f"source_key={source_key}")
    print(f"source_txt={source_txt}")
    print(f"preview_html={out_html}")


if __name__ == "__main__":
    main()
