from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import sys

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from step0.shared_config import build_local_paths


def _latest_output_dir(root: Path) -> Path:
    candidates = [path for path in root.iterdir() if path.is_dir()]
    if not candidates:
        raise RuntimeError(f"no output directories found under: {root}")
    candidates.sort(key=lambda item: item.stat().st_mtime)
    return candidates[-1]


def _copy_images(src_dir: Path, dst_dir: Path) -> int:
    dst_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    for pattern in ["*.png", "*.jpg", "*.jpeg", "*.webp", "*.gif", "*.bmp"]:
        for path in sorted(src_dir.glob(pattern)):
            shutil.copy2(path, dst_dir / path.name)
            count += 1
    return count


def assemble() -> Path:
    paths = build_local_paths()
    latest_dir = paths["latest_artifacts"]
    if latest_dir.exists():
        shutil.rmtree(latest_dir)
    latest_dir.mkdir(parents=True, exist_ok=True)

    digest_src = paths["step1_reports"] / "latest.md"
    report_src = paths["step2_outputs"] / "final_reports" / "latest.md"
    images_src = _latest_output_dir(paths["step3_outputs"])

    if not digest_src.exists():
        raise RuntimeError(f"step1 output not found: {digest_src}")
    if not report_src.exists():
        raise RuntimeError(f"step2 final report not found: {report_src}")

    shutil.copy2(digest_src, latest_dir / "news_digest.md")
    shutil.copy2(report_src, latest_dir / "final_analysis_report.md")
    image_count = _copy_images(images_src, latest_dir / "images")

    manifest = latest_dir / "manifest.txt"
    manifest.write_text(
        "\n".join(
            [
                "news_digest.md",
                "final_analysis_report.md",
                f"images/{image_count} files",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return latest_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Assemble final simplified artifacts into step/artifacts/latest.")
    parser.parse_args()
    latest_dir = assemble()
    print(f"artifacts_ready={latest_dir}")


if __name__ == "__main__":
    main()