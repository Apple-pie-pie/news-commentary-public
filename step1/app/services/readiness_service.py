from __future__ import annotations


def evaluate_readiness(settings: dict, secrets: dict, sources: dict) -> dict:
    tencent = secrets.get("tencent", {})
    ses = secrets.get("ses", {})
    tushare = secrets.get("tushare", {})

    checks = {
        "dry_run_only": bool(settings.get("runtime", {}).get("dry_run_only", True)),
        "tencent_secret_ready": bool(tencent.get("secret_id") and tencent.get("secret_id") != "REPLACE_ME"),
        "cos_bucket_ready": bool(secrets.get("cos", {}).get("raw_temp_bucket")),
        "ses_smtp_ready": bool(ses.get("smtp_host") and ses.get("smtp_username") and ses.get("smtp_password")),
        "tushare_token_ready": bool(tushare.get("token") and tushare.get("token") != "REPLACE_ME"),
        "tushare_source_ready": bool(settings.get("sources", {}).get("tushare_enabled", True)),
    }

    all_ready = all(v for k, v in checks.items() if k not in {"dry_run_only"})
    return {"checks": checks, "all_ready_for_live": all_ready}
