from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agent_pipeline.storage import DEFAULT_COS_PREFIX, sync_reports_inputs_from_cos

def main() -> None:
    reports_dir = Path("reports")
    cos_prefix = os.getenv("COS_PREFIX", DEFAULT_COS_PREFIX)
    result = sync_reports_inputs_from_cos(reports_dir, cos_prefix=cos_prefix)
    print(
        {
            "status": result.get("status"),
            "bucket": result.get("bucket"),
            "downloaded_count": result.get("downloaded_count"),
            "sync_full": result.get("sync_full"),
            "downloaded_preview": result.get("downloaded_preview", []),
        }
    )


if __name__ == "__main__":
    main()
