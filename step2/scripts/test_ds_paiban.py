from __future__ import annotations

import os
import sys
from datetime import datetime, UTC
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agent_pipeline.agent_d import run_agent_d
from app.agent_pipeline.storage import (  # noqa: SLF001
    DEFAULT_COS_OUTPUT_BUCKET,
    _cos_client,
    _join_key,
    upload_directory_to_cos,
)
from app.common.settings import load_settings


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def _to_markdown_from_text(text: str) -> str:
    value = (text or "").replace("\r\n", "\n").strip()
    if not value:
        return ""
    paragraphs = [p.strip() for p in value.split("\n\n") if p.strip()]
    return "\n\n".join(paragraphs)


def _find_latest_synthesis_input(root: Path) -> Path | None:
    candidates = list((root / "outputs" / "agent_runs").glob("*/*/synthesis_input_zh.md"))
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_mtime)
    return candidates[-1]


def _load_source_text(out_dir: Path) -> tuple[str, str]:
    explicit = os.getenv("PIPELINE_DS_SOURCE_PATH", "").strip()
    if explicit:
        p = Path(explicit)
        if not p.is_absolute():
            p = (ROOT / explicit).resolve()
        if not p.exists() or not p.is_file():
            raise RuntimeError(f"PIPELINE_DS_SOURCE_PATH not found: {p}")
        txt = _read_text(p)
        (out_dir / "source_used.txt").write_text(txt, encoding="utf-8")
        return txt, str(p)

    # Default behavior: same as original program for Agent D input source.
    # Use latest outputs/agent_runs/*/*/synthesis_input_zh.md when available.
    latest_synthesis = _find_latest_synthesis_input(ROOT)
    if latest_synthesis is not None and latest_synthesis.exists():
        txt = _read_text(latest_synthesis)
        (out_dir / "source_used.txt").write_text(txt, encoding="utf-8")
        return txt, str(latest_synthesis)

    client, _, _, _ = _cos_client()
    bucket = os.getenv("COS_OUTPUT_BUCKET", DEFAULT_COS_OUTPUT_BUCKET).strip() or DEFAULT_COS_OUTPUT_BUCKET
    root_prefix = os.getenv("PIPELINE_COS_ROOT_PREFIX", "").strip().strip("/")
    source_key = os.getenv("PIPELINE_DS_SOURCE_KEY", "lasted/lasted.txt").strip() or "lasted/lasted.txt"
    key = _join_key(root_prefix, source_key) if root_prefix else source_key

    local_source = out_dir / "source_used.txt"
    client.download_file(Bucket=bucket, Key=key, DestFilePath=str(local_source))
    return _read_text(local_source), f"cos://{bucket}/{key}"


def _build_paiban_html(markdown_text: str) -> str:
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

        wait_timeout = int(os.getenv("PIPELINE_MDNICE_WAIT_TIMEOUT", "120"))
        browser_ws_endpoint = os.getenv("PIPELINE_MDNICE_BROWSER_WS_ENDPOINT", "").strip() or None
        browser_token = os.getenv("PIPELINE_MDNICE_BROWSER_TOKEN", "").strip() or None

        return to_wechat(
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
        return "<!-- mdnice fallback: " + str(exc).replace("--", "") + " -->\n" + markdown_text


def main() -> None:
    settings = load_settings(ROOT)

    if not (settings.models.deepseek_api_key or "").strip():
        raise RuntimeError("missing DeepSeek API key")

    ts = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    out_dir = ROOT / "outputs" / "ds_paiban_test" / ts
    out_dir.mkdir(parents=True, exist_ok=True)

    source_text, source_ref = _load_source_text(out_dir)

    run_date = datetime.now(UTC).strftime("%Y-%m-%d")
    ds_markdown = run_agent_d(
        deepseek_api_base=settings.models.deepseek_api_base,
        deepseek_api_key=settings.models.deepseek_api_key,
        model_name=settings.models.agent_d,
        temperature=settings.models.temp_d,
        prompt_path=ROOT / "configs" / "prompts" / "agent_d.md",
        synthesis_input_zh=source_text,
        run_date=run_date,
    )

    ds_md_path = out_dir / "ds_output.md"
    ds_txt_path = out_dir / "ds_output.txt"
    ds_md_path.write_text(ds_markdown, encoding="utf-8")
    ds_txt_path.write_text(ds_markdown, encoding="utf-8")

    paiban_html = _build_paiban_html(_to_markdown_from_text(ds_markdown))
    paiban_path = out_dir / "ds_output_paiban.html"
    paiban_path.write_text(paiban_html, encoding="utf-8")

    # Optional upload for test artifacts.
    upload_enabled = os.getenv("PIPELINE_DS_TEST_UPLOAD_TO_COS", "0") == "1"
    if upload_enabled:
        cos_root_prefix = os.getenv("PIPELINE_COS_ROOT_PREFIX", "").strip().strip("/")

        lasted_dir = out_dir / "_upload_lasted"
        lasted_dir.mkdir(parents=True, exist_ok=True)
        (lasted_dir / "lasted_ds_test.md").write_text(ds_markdown, encoding="utf-8")
        (lasted_dir / "lasted_ds_test.txt").write_text(ds_markdown, encoding="utf-8")
        (lasted_dir / "lasted_paiban_test").write_text(paiban_html, encoding="utf-8")

        remote_prefix = f"{cos_root_prefix}/lasted" if cos_root_prefix else "lasted"
        upload_result = upload_directory_to_cos(local_path=lasted_dir, remote_prefix=remote_prefix)
        print(f"upload_status={upload_result.get('status')}")
        print(f"upload_bucket={upload_result.get('bucket')}")
        print(f"upload_remote_prefix={upload_result.get('remote_prefix')}")
        print(f"upload_count={upload_result.get('uploaded_count')}")

    print("ds_paiban_test_status=ok")
    print(f"source={source_ref}")
    print(f"out_dir={out_dir}")
    print(f"ds_md={ds_md_path}")
    print(f"ds_txt={ds_txt_path}")
    print(f"paiban_html={paiban_path}")


if __name__ == "__main__":
    main()
