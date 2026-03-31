from __future__ import annotations

import os
import sys
import shutil
from datetime import datetime, UTC
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agent_pipeline.main import run_pipeline
from app.agent_pipeline.storage import upload_directory_to_cos
from app.common.settings import load_settings


def _to_markdown_from_text(text: str) -> str:
    value = (text or "").replace("\r\n", "\n").strip()
    if not value:
        return ""
    paragraphs = [p.strip() for p in value.split("\n\n") if p.strip()]
    return "\n\n".join(paragraphs)


def _build_lasted_paiban(src_text_path: Path, out_path: Path) -> None:
    src_text = src_text_path.read_text(encoding="utf-8", errors="ignore")
    markdown_text = _to_markdown_from_text(src_text)

    html = ""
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
        # Fallback: keep pipeline stable even if mdnice/playwright is unavailable.
        html = (
            "<!-- mdnice format fallback due to error: "
            + str(exc).replace("--", "")
            + " -->\n"
            + markdown_text
        )

    out_path.write_text(html, encoding="utf-8")


def _build_final_package(
    *,
    output_root: Path,
    run_date: str,
    run_id: str,
    run_dir: Path,
    publish_paths: dict,
) -> Path:
    package_dir = output_root / "最终成果" / run_date / run_id
    package_dir.mkdir(parents=True, exist_ok=True)

    copied: list[Path] = []

    # Copy publisher outputs (latest/permanent final report artifacts).
    for _, src in (publish_paths or {}).items():
        if not src:
            continue
        sp = Path(str(src))
        if not sp.exists() or not sp.is_file():
            continue
        dp = package_dir / sp.name
        shutil.copy2(sp, dp)
        copied.append(dp)

    # Copy run-local final artifacts if present.
    for name in ["final_article_zh.md", "synthesis_input_zh.md", "final_translation_artifacts.md"]:
        sp = run_dir / name
        if sp.exists() and sp.is_file():
            dp = package_dir / sp.name
            shutil.copy2(sp, dp)
            copied.append(dp)

    manifest = package_dir / "manifest.md"
    lines = [
        "# 最终成果清单",
        "",
        f"- run_date: {run_date}",
        f"- run_id: {run_id}",
        "",
        "## 文件",
    ]
    for p in sorted(copied, key=lambda x: x.name):
        lines.append(f"- {p.name} ({p.stat().st_size} bytes)")
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return package_dir


def _pick_latest_readable(package_dir: Path, run_id: str) -> Path:
    txt_candidates = [
        package_dir / f"readable-{run_id}.txt",
        package_dir / "latest_readable.txt",
    ]
    for p in txt_candidates:
        if p.exists() and p.is_file():
            return p

    txt_files = sorted([p for p in package_dir.glob("*.txt") if p.is_file()], key=lambda x: x.name)
    if txt_files:
        return txt_files[-1]

    # Fallback to markdown if no readable txt exists.
    candidates = [
        package_dir / f"document-{run_id}.md",
        package_dir / "latest.md",
    ]
    for p in candidates:
        if p.exists() and p.is_file():
            return p

    md_files = sorted([p for p in package_dir.glob("*.md") if p.is_file()], key=lambda x: x.name)
    if md_files:
        return md_files[-1]
    raise RuntimeError(f"no readable txt or markdown file found in final package: {package_dir}")


def _pick_latest_markdown(package_dir: Path, run_id: str) -> Path | None:
    md_candidates = [
        package_dir / f"document-{run_id}.md",
        package_dir / "latest.md",
        package_dir / f"{run_id}.md",
        package_dir / "final_article_zh.md",
    ]
    for p in md_candidates:
        if p.exists() and p.is_file():
            return p

    md_files = sorted([p for p in package_dir.glob("*.md") if p.is_file()], key=lambda x: x.name)
    if md_files:
        return md_files[-1]
    return None


def main() -> None:
    settings = load_settings(ROOT)

    # Stable defaults for full pipeline execution.
    os.environ.setdefault("PYTORCH_ALLOC_CONF", "expandable_segments:True")
    os.environ.setdefault("PIPELINE_ALLOW_SCHEMA_FALLBACK", "0")
    os.environ.setdefault("PIPELINE_TRACE_IO", "1")
    os.environ.setdefault("PIPELINE_B_BATCH_CHARS", "6000")
    os.environ.setdefault("PIPELINE_DISCUSS_PROMPT_MAX_INPUT_CHARS", "8000")
    os.environ.setdefault("PIPELINE_REQUIRE_DEEPSEEK", "1")

    # DeepSeek transport stability defaults (D/E shared)
    os.environ.setdefault("PIPELINE_DEEPSEEK_RETRIES", "1000")
    os.environ.setdefault("PIPELINE_DEEPSEEK_CONNECT_TIMEOUT", "30")
    os.environ.setdefault("PIPELINE_DEEPSEEK_READ_TIMEOUT", "300")
    os.environ.setdefault("PIPELINE_DEEPSEEK_RETRY_SLEEP_SECONDS", "1")

    # Agent D defaults (full-input generation)
    os.environ.setdefault("PIPELINE_D_MAX_TOKENS", "5000")

    # Agent E stability defaults (fact-check chunking)
    os.environ.setdefault("PIPELINE_E_MAX_PROMPT_CHARS", "80000")
    os.environ.setdefault("PIPELINE_E_SOURCE_MAX_CHARS", "40000")
    os.environ.setdefault("PIPELINE_E_CHUNK_CHARS", "1800")
    os.environ.setdefault("PIPELINE_E_MAX_TOKENS", "2800")

    meta = run_pipeline(settings)

    run_date = str(meta.get("run_date", "")).strip()
    run_id = str(meta.get("run_id", "")).strip()
    if not run_date or not run_id:
        raise RuntimeError("missing run_date/run_id in pipeline result meta")

    run_dir = settings.runtime.output_dir / "agent_runs" / run_date / run_id
    if not run_dir.exists():
        raise RuntimeError(f"run output dir not found: {run_dir}")

    publish_paths = meta.get("publish_paths", {}) if isinstance(meta, dict) else {}
    final_package_dir = _build_final_package(
        output_root=settings.runtime.output_dir,
        run_date=run_date,
        run_id=run_id,
        run_dir=run_dir,
        publish_paths=publish_paths,
    )

    # Always perform COS upload by default, even when run locally.
    upload_enabled = os.getenv("PIPELINE_UPLOAD_TO_COS", "1") == "1"
    if upload_enabled:
        # Root prefix in COS. Empty means upload directly under bucket root.
        cos_root_prefix = os.getenv("PIPELINE_COS_ROOT_PREFIX", "").strip().strip("/")
        # Upload #1: versioned sortable folder under 最终结果/YYYYMMDD-HHMMSS
        sortable_ts = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        version_folder = f"{sortable_ts}-{run_id}"
        remote_prefix_v = f"{cos_root_prefix}/最终结果/{version_folder}" if cos_root_prefix else f"最终结果/{version_folder}"
        upload_v = upload_directory_to_cos(local_path=final_package_dir, remote_prefix=remote_prefix_v)

        # Upload #2: stable latest entry under lasted with both txt + md
        latest_txt_src = _pick_latest_readable(final_package_dir, run_id)
        latest_md_src = _pick_latest_markdown(final_package_dir, run_id)

        latest_dir = final_package_dir.parent / "_lasted_upload"
        latest_dir.mkdir(parents=True, exist_ok=True)
        latest_txt_dst = latest_dir / "lasted.txt"
        shutil.copy2(latest_txt_src, latest_txt_dst)

        latest_md_dst = latest_dir / "lasted.md"
        if latest_md_src is not None:
            shutil.copy2(latest_md_src, latest_md_dst)
        else:
            # Fallback: generate a markdown body from readable txt to keep lasted.md always present.
            txt_content = latest_txt_src.read_text(encoding="utf-8", errors="ignore")
            latest_md_dst.write_text(_to_markdown_from_text(txt_content) + "\n", encoding="utf-8")

        # Build wechat-formatted content from DS txt and upload as fixed name: lasted_paiban
        paiban_dst = latest_dir / "lasted_paiban"
        _build_lasted_paiban(latest_txt_src, paiban_dst)
        # Also keep an explicit html-suffix copy for direct browser/file-type handling.
        paiban_html_dst = latest_dir / "lasted_paiban.html"
        shutil.copy2(paiban_dst, paiban_html_dst)

        remote_prefix_l = f"{cos_root_prefix}/lasted" if cos_root_prefix else "lasted"
        upload_l = upload_directory_to_cos(local_path=latest_dir, remote_prefix=remote_prefix_l)

        # Upload #3: final single output under 最终输出/<run_id>/final.txt
        final_single_dir = final_package_dir.parent / "_final_single_upload"
        final_single_dir.mkdir(parents=True, exist_ok=True)
        final_single_dst = final_single_dir / "final.txt"
        shutil.copy2(latest_txt_src, final_single_dst)
        remote_prefix_f = f"{cos_root_prefix}/最终输出/{run_id}" if cos_root_prefix else f"最终输出/{run_id}"
        upload_f = upload_directory_to_cos(local_path=final_single_dir, remote_prefix=remote_prefix_f)

        print("upload_status=ok")
        print(f"upload_bucket={upload_v.get('bucket')}")
        print(f"upload_remote_prefix_versioned={upload_v.get('remote_prefix')}")
        print(f"upload_count_versioned={upload_v.get('uploaded_count')}")
        print(f"upload_remote_prefix_lasted={upload_l.get('remote_prefix')}")
        print(f"upload_count_lasted={upload_l.get('uploaded_count')}")
        print(f"upload_remote_prefix_final={upload_f.get('remote_prefix')}")
        print(f"upload_count_final={upload_f.get('uploaded_count')}")
        print(f"lasted_source_txt={latest_txt_src}")
        print(f"lasted_source_md={latest_md_src}")
    else:
        print("upload_status=skipped")

    print(f"run_id={run_id}")
    print(f"run_date={run_date}")
    print(f"run_output_dir={run_dir}")
    print(f"final_package_dir={final_package_dir}")


if __name__ == "__main__":
    main()
