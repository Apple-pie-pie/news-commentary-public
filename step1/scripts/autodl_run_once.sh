#!/usr/bin/env bash
set -euo pipefail

# One-shot job runner for AutoDL instances.
# Required env vars can be overridden by caller.
DEFAULT_PROJECT_DIR="${HOME:-/tmp}/autodl-tmp/your-project"
PROJECT_DIR="${PROJECT_DIR:-$DEFAULT_PROJECT_DIR}"
VENV_DIR="${VENV_DIR:-$PROJECT_DIR/.venv}"
PYTHON_BIN="${PYTHON_BIN:-$VENV_DIR/bin/python}"
WITH_BACKUP="${WITH_BACKUP:-1}"
ALLOW_DRY_RUN="${ALLOW_DRY_RUN:-0}"
SHUTDOWN_AFTER="${SHUTDOWN_AFTER:-0}"

cd "$PROJECT_DIR"

if [ ! -x "$PYTHON_BIN" ]; then
  echo "python not found at $PYTHON_BIN"
  exit 21
fi

ARGS=()
if [ "$WITH_BACKUP" = "1" ]; then
  ARGS+=("--with-backup")
fi
if [ "$ALLOW_DRY_RUN" = "1" ]; then
  ARGS+=("--allow-dry-run")
fi
if [ "$SHUTDOWN_AFTER" = "1" ]; then
  ARGS+=("--shutdown-after")
fi

export PYTHONPATH="$PROJECT_DIR:${PYTHONPATH:-}"
"$PYTHON_BIN" -m scripts.run_daily "${ARGS[@]}"
