from __future__ import annotations

from datetime import datetime, timedelta


class RetentionService:
    def mark_expired(self, items: list[dict], retention_days: int) -> list[dict]:
        expire_before = datetime.utcnow() - timedelta(days=retention_days)
        for item in items:
            is_representative = bool(item.get("is_representative", False))
            
            # Representative items (cluster center) → permanent storage
            if is_representative:
                item["storage_mode"] = "permanent"
            else:
                # Non-representative: check if expired
                fetch_time = item.get("fetch_time")
                is_expired = bool(fetch_time and fetch_time < expire_before)
                item["storage_mode"] = "expired" if is_expired else "temporary"
        
        return items
