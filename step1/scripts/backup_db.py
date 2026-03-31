from __future__ import annotations

from datetime import datetime
from pathlib import Path
import shutil


def main() -> None:
    src = Path("data/db/news_hub.db")
    if not src.exists():
        print("database not found")
        return
    Path("backups").mkdir(parents=True, exist_ok=True)
    date_key = datetime.now().strftime("%Y%m%d")
    dst = Path("backups") / f"news_hub_{date_key}.db"
    shutil.copy2(src, dst)
    print(f"backup created: {dst}")


if __name__ == "__main__":
    main()
