# 06 Failure Handling

## 1. Dossier Read Failure
- Fallback to `full_text` in `latest.json`.

## 2. Agent A JSON Failure
- Retry once.
- If still failing, mark item `a_failed` and continue next item.

## 3. Agent B JSON Failure
- Retry once.
- If still failing, mark item `b_failed` and continue next item.

## 4. Debate Failure
- Skip debate for this item.
- Keep A/B initial outputs.

## 5. Agent C Failure
- Emit fallback structured summary report.
- Ensure daily output still exists.

## 6. Logging
- Stage exceptions written to `outputs/logs/pipeline-*.log`.
- Per-item status in `outputs/agent_runs/{date}/{run_id}/per_item_results.json`.
