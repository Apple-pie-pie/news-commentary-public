from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from step0.shared_config import apply_env_file, build_local_paths


def _announce_stage(stage_key: str, label: str) -> None:
    print(f"[stage] {stage_key}|{label}", flush=True)


def _run(command: list[str], cwd: Path, env: dict[str, str]) -> None:
    print(f"[cmd] {' '.join(command)}", flush=True)
    subprocess.run(command, cwd=str(cwd), env=env, check=True)


def _command_exists(command: str) -> bool:
    for path_dir in os.environ.get("PATH", "").split(os.pathsep):
        if not path_dir:
            continue
        candidate = Path(path_dir) / command
        if candidate.exists():
            return True
        if os.name == "nt":
            for ext in [".exe", ".cmd", ".bat"]:
                if candidate.with_suffix(ext).exists():
                    return True
    return False


def _run_step3(paths: dict[str, Path], env: dict[str, str]) -> None:
    readable_report = paths["step2_outputs"] / "final_reports" / "latest_readable.txt"
    if not readable_report.exists():
        raise RuntimeError(f"step2 readable report not found: {readable_report}")

    step3_input = paths["step3_root"] / "input.txt"
    shutil.copy2(readable_report, step3_input)

    node_modules = paths["step3_root"] / "node_modules"
    if _command_exists("node"):
        if not node_modules.exists():
            if not _command_exists("npm"):
                raise RuntimeError("node is available but npm is not available; cannot install step3 dependencies")
            _run(["npm", "install"], cwd=paths["step3_root"], env=env)
        _run(["node", "src/generate.js", "--text-file", "input.txt"], cwd=paths["step3_root"], env=env)
        return

    if os.name == "nt":
        _run(
            [
                "powershell",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                "generate.ps1",
                "-TextFile",
                "input.txt",
            ],
            cwd=paths["step3_root"],
            env=env,
        )
        return

    raise RuntimeError("step3 requires either node or Windows PowerShell, but neither execution path is available")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local end-to-end news pipeline.")
    parser.add_argument("--date", help="Business date in YYYY-MM-DD. Default: previous natural day in configured timezone")
    parser.add_argument("--upload-cos", action="store_true", help="Upload assembled artifacts to Tencent COS after local pipeline succeeds.")
    parser.add_argument("--send-email", action="store_true", help="Send the final report email after local artifacts are ready.")
    args = parser.parse_args()

    _announce_stage("environment", "准备环境")
    apply_env_file(override=False)
    paths = build_local_paths()
    env = os.environ.copy()

    env["PIPELINE_SYNC_FROM_COS"] = "0"
    env["PIPELINE_REPORTS_DIR"] = str(paths["step1_reports"])
    env["PIPELINE_OUTPUT_DIR"] = str(paths["step2_outputs"])

    step1_command = [sys.executable, "scripts/run_local_only.py"]
    if args.date:
        step1_command.extend(["--date", args.date])
    _announce_stage("step1", "step1 抓取与归一化")
    _run(step1_command, cwd=paths["step1_root"], env=env)
    _announce_stage("verify", "step2 结构校验")
    _run([sys.executable, "scripts/verify_structured_data.py"], cwd=paths["step2_root"], env=env)
    _announce_stage("step2", "step2 Agent 深度分析")
    _run([sys.executable, "scripts/run_agent_pipeline.py"], cwd=paths["step2_root"], env=env)

    _announce_stage("step3", "step3 图片生成")
    _run_step3(paths, env)

    _announce_stage("assemble", "整理最终产物")
    _run([sys.executable, "assemble_artifacts.py"], cwd=paths["workspace_root"] / "step", env=env)

    if args.upload_cos:
        _announce_stage("upload", "上传 COS")
        _run([sys.executable, "upload_to_cos.py"], cwd=paths["step5_root"], env=env)

    if args.send_email:
        _announce_stage("email", "发送邮件")
        _run([sys.executable, "send_report_email.py"], cwd=paths["step4_root"], env=env)


if __name__ == "__main__":
    main()
