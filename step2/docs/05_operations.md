# 05 Operations

## Daily
1. Sync latest report and dossier files to `reports/`.
2. Run `python scripts/verify_structured_data.py`.
3. Run `python scripts/warmup_models.py`.
4. Run `python scripts/run_agent_pipeline.py`.
5. Check `outputs/logs/` and final report files.

## Replay One Day
- Replace `reports/latest.json` with target day data.
- Re-run pipeline.

## Key Metrics
- Input count vs deep-analysis count.
- Item failure count (`a_failed`, `b_failed`).
- Debate skip count.
- Total run time.
