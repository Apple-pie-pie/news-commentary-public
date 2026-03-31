# 04 Deployment

## 1. Host
- AutoDL GPU host with internet access to Hugging Face API.
- Python 3.10+.

## 2. Install
```bash
pip install -r requirements.txt
```

## 3. Environment
- Copy `.env.example` to `.env`.
- Set HF API and runtime values.

Required HF fields:

- `HF_API_BASE`
- `HF_API_KEY`

## 4. Model Access
- Ensure your HF token has access to configured models.
- For gated models, complete access requests in HF web UI first.

## 5. Warmup
```bash
python scripts/warmup_models.py
```

## 6. Run
```bash
python scripts/run_agent_pipeline.py
```

## 7. Output Paths
- Run artifacts: `outputs/agent_runs/{date}/{run_id}/`
- Final report: `outputs/final_reports/{date}/`
- Logs: `outputs/logs/`

## 8. Tencent COS Setup

Set these env vars in `.env`:

- `COS_REGION` (for your buckets: `ap-guangzhou`)
- `COS_INPUT_BUCKET` (e.g. `news-report-perm-1409516856`)
- `COS_OUTPUT_BUCKET` (e.g. `news-report-perm-1409516856`)
- `COS_PREFIX` (optional root prefix for input objects)
- `COS_OUTPUT_PREFIX` (output upload prefix)
- `COS_SECRET_ID`
- `COS_SECRET_KEY`
- `COS_SESSION_TOKEN` (optional, if using temporary credentials)

Pull whitelisted inputs from COS:

```bash
python scripts/sync_from_cos.py
```

Push local outputs to COS:

```bash
python scripts/sync_to_cos.py
```
