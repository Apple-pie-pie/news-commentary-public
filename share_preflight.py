from __future__ import annotations

import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent

BLOCKED_PATHS = [
    "step0/secrets.env",
    "step2/.env",
    "step3/.env",
    "step3/.env.remote",
    "frontend/.env",
    ".venv",
    ".remote-venv",
    "frontend/node_modules",
    "frontend/dist",
    "step3/node_modules",
    "step1/data/db",
    "step1/data/cookies",
    "step1/data/logs",
    "step1/data/runtime_cache",
]

SENSITIVE_VALUE_HEX = [
    "3131372e35302e33342e3434",
    "3131372e35302e3138362e38",
    "323936353637353632394071712e636f6d",
    "4d61757269636531353231333338406f75746c6f6f6b2e636f6d",
    "414b494464385365685946647231317258334d5553487670686d68516876315574384334",
    "6a465a6a6a7273686556456f45704c754b67344d5a68685a62655a4e32577a4b",
    "736b2d3330666635373663313764323461336139613437306162653134366265383231",
    "68665f714d5675565848596e59674374744e52616956616e6865655875686a686978684656",
    "6335303339313633666533636134636136376231613566306263323866383537323337656536636638336565306535336561313337386137",
    "4e487a635f323032365f41646d696e213932",
    "303932304d61757269636531333338",
]

TEXT_SUFFIXES = {
    ".py",
    ".ps1",
    ".sh",
    ".md",
    ".txt",
    ".json",
    ".yaml",
    ".yml",
    ".env",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".html",
    ".css",
    ".sql",
}

SKIP_PARTS = {
    ".git",
    ".venv",
    ".remote-venv",
    "node_modules",
    "dist",
    "__pycache__",
}


def decode_sensitive_values() -> list[str]:
    return [bytes.fromhex(value).decode("utf-8") for value in SENSITIVE_VALUE_HEX]


def is_template_file(path: Path) -> bool:
    lower_name = path.name.lower()
    lower_path = str(path.as_posix()).lower()
    return (
        lower_name.endswith(".example")
        or ".example." in lower_name
        or "sample" in lower_name
        or "template" in lower_name
        or lower_path.endswith(".env.example")
    )


def iter_text_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_PARTS for part in path.parts):
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        if is_template_file(path):
            continue
        files.append(path)
    return files


def scan_blocked_paths() -> list[str]:
    issues: list[str] = []
    for relative_path in BLOCKED_PATHS:
        target = REPO_ROOT / relative_path
        if target.exists():
            issues.append(f"发现不应分享的本地文件或目录: {relative_path}")
    return issues


def scan_sensitive_values() -> list[str]:
    issues: list[str] = []
    sensitive_values = decode_sensitive_values()
    for path in iter_text_files(REPO_ROOT):
        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for value in sensitive_values:
            if value in content:
                relative_path = path.relative_to(REPO_ROOT).as_posix()
                issues.append(f"发现真实敏感值: {relative_path} -> {value[:16]}...")
    return issues


def main() -> int:
    issues = [*scan_blocked_paths(), *scan_sensitive_values()]
    print("=" * 64)
    print("Share Preflight Check")
    print("=" * 64)
    if issues:
        print("FAIL")
        for issue in issues:
            print(f"- {issue}")
        print("\n请先处理以上问题，再分享仓库。")
        return 1
    print("PASS")
    print("未发现禁止分享的本地文件、目录或已知真实敏感值。")
    return 0


if __name__ == "__main__":
    sys.exit(main())