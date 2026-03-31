from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agent_pipeline.storage import DEFAULT_COS_OUTPUT_PREFIX, upload_directory_to_cos


def main() -> None:
    local_root = Path("outputs")
    remote_prefix = os.getenv("COS_OUTPUT_PREFIX", DEFAULT_COS_OUTPUT_PREFIX)
    result = upload_directory_to_cos(local_root, remote_prefix=remote_prefix)
    print(
        {
            "status": result.get("status"),
            "bucket": result.get("bucket"),
            "remote_prefix": result.get("remote_prefix"),
            "uploaded_count": result.get("uploaded_count"),
            "uploaded_preview": result.get("uploaded", [])[:10],
        }
    )


if __name__ == "__main__":
    main()
