# Deployment Guide

## 1. Server prerequisites
- Ubuntu LTS on Tencent Cloud Lighthouse
- Python 3.10+
- nginx, systemd, cron

## 2. Project setup
```bash
git clone <your-repo>
cd xinwenzaocan
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

## 3. Configure
- Fill `config/settings.yaml`
- Fill `config/secrets.yaml`
- Fill `config/sources.yaml`
- Put Substack cookies at `data/cookies/substack_cookies.json`

## 4. Start API service
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## 5. Reverse proxy
- Configure nginx to proxy to `127.0.0.1:8000`
- Enable HTTPS for your domain

## 6. Daily execution options
- Use built-in APScheduler from app startup
- Or run `python scripts/run_daily.py` from cron

## 7. Backup
- Run `python scripts/backup_db.py`
- Upload backup to COS permanent bucket in your deploy pipeline

## 8. AutoDL scheduled architecture (recommended)
- Keep Tencent Cloud as control plane (COS + scheduler), AutoDL only for burst compute.
- Do NOT keep API always-on in AutoDL for this mode.

### 8.1 One-shot run command on AutoDL
```bash
bash scripts/autodl_run_once.sh
```

This executes `scripts/run_daily.py` with:
- lock file guard to avoid duplicate runs,
- readiness check before live run,
- JSON output persisted to `data/runtime_cache/last_run_result.json`,
- optional DB backup after success.

### 8.2 Suggested external scheduler flow
1. Scheduler triggers AutoDL power on.
2. Wait for SSH ready.
3. Execute `bash scripts/autodl_run_once.sh` remotely.
4. Collect logs/result JSON.
5. Power off AutoDL.

### 8.3 Required config for scheduled live mode
- `config/settings.yaml`:
	- `runtime.dry_run_only: false`
	- `scheduler.enabled: false` (avoid double scheduling when external scheduler is used)
