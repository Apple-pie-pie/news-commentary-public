from __future__ import annotations

from pathlib import Path
import shutil


def main() -> None:
    temp_dir = Path("outputs/debug")
    if temp_dir.exists():
        shutil.rmtree(temp_dir)
    temp_dir.mkdir(parents=True, exist_ok=True)
    print("cleaned outputs/debug")


if __name__ == "__main__":
    main()
