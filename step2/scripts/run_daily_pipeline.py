from __future__ import annotations

import subprocess
import sys
import time
import os
from typing import Tuple


def run_step(cmd: list[str]) -> None:
    print("running:", " ".join(cmd))
    subprocess.run(cmd, check=True)


def run_verify_with_source(cmd: list[str]) -> Tuple[str, str]:
    print("running:", " ".join(cmd))
    result = subprocess.run(cmd, check=True, capture_output=True, text=True)
    stdout = (result.stdout or "").strip()
    stderr = (result.stderr or "").strip()
    if stdout:
        print(stdout)
    if stderr:
        print(stderr)

    source = "unknown"
    marker = " from "
    # Expected line example: ok: validated 18 items from reports/final/latest.md
    for line in stdout.splitlines():
        if marker in line:
            source = line.split(marker, 1)[1].strip()
    print(f"resolved input source: {source}")
    return source, stdout


def main() -> None:
    skip_warmup = os.getenv("PIPELINE_SKIP_WARMUP", "1") == "1"
    steps = [
        ("校验输入", [sys.executable, "scripts/verify_structured_data.py"], "verify"),
        ("主流程分析", [sys.executable, "scripts/run_agent_pipeline.py"], "run"),
    ]
    if not skip_warmup:
        steps.insert(2, ("模型预热", [sys.executable, "scripts/warmup_models.py"], "run"))
    else:
        print("[进度] 跳过模型预热（PIPELINE_SKIP_WARMUP=1）")

    total = len(steps)
    for idx, (name, cmd, mode) in enumerate(steps, start=1):
        print(f"[进度 {idx}/{total}] 开始{name}...")
        started = time.time()
        if mode == "verify":
            run_verify_with_source(cmd)
        else:
            run_step(cmd)
        elapsed = time.time() - started
        print(f"[进度 {idx}/{total}] 完成{name}，耗时 {elapsed:.1f}s")

    print("[进度 100%] 日常流程执行完成")


if __name__ == "__main__":
    main()
