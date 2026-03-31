#!/usr/bin/env bash
set -euo pipefail

MODE="${1:-help}"
INSTALL_DEPS="${REMOTE_TEST_INSTALL:-0}"
WORKSPACE_ROOT="$(pwd)"
RUNTIME_DIR="$WORKSPACE_ROOT/remote-tests/.runtime"
LOG_DIR="$RUNTIME_DIR/logs"
PID_FILE="$RUNTIME_DIR/web.pid"
WEB_LOG="$LOG_DIR/web.log"
PLAYWRIGHT_DIR="$RUNTIME_DIR/playwright"
VENV_DIR="$WORKSPACE_ROOT/.remote-venv"
STEP1_ROOT="$WORKSPACE_ROOT/step1"
STEP2_ROOT="$WORKSPACE_ROOT/step2"
STEP3_ROOT="$WORKSPACE_ROOT/step3"
STEP4_ROOT="$WORKSPACE_ROOT/step4"
STEP5_ROOT="$WORKSPACE_ROOT/step5"
FRONTEND_ROOT="$WORKSPACE_ROOT/frontend"
WEB_HOST="${REMOTE_WEB_HOST:-127.0.0.1}"
WEB_PORT="${REMOTE_WEB_PORT:-8000}"

PYTHON_BIN=""
NPM_BIN=""
NODE_BIN=""

ensure_runtime_dirs() {
  mkdir -p "$LOG_DIR" "$PLAYWRIGHT_DIR"
}

resolve_system_python() {
  if command -v python3 >/dev/null 2>&1; then
    echo python3
    return
  fi
  if command -v python >/dev/null 2>&1; then
    echo python
    return
  fi
  echo "python3 or python not found" >&2
  exit 1
}

resolve_python() {
  if [[ -x "$VENV_DIR/bin/python" ]]; then
    echo "$VENV_DIR/bin/python"
    return
  fi
  resolve_system_python
}

resolve_node() {
  if command -v node >/dev/null 2>&1; then
    echo node
    return
  fi
  echo "node not found" >&2
  exit 1
}

resolve_npm() {
  if command -v npm >/dev/null 2>&1; then
    echo npm
    return
  fi
  echo "npm not found" >&2
  exit 1
}

activate_runtime_python() {
  PYTHON_BIN="$(resolve_python)"
}

ensure_venv() {
  local base_python
  base_python="$(resolve_system_python)"
  if [[ ! -x "$VENV_DIR/bin/python" ]]; then
    "$base_python" -m venv "$VENV_DIR"
  fi
  PYTHON_BIN="$VENV_DIR/bin/python"
}

bootstrap() {
  ensure_runtime_dirs
  ensure_venv
  "$PYTHON_BIN" -m pip install --upgrade pip
  "$PYTHON_BIN" -m pip install -r step1/requirements.txt
  "$PYTHON_BIN" -m pip install -r step2/requirements.txt
  if [[ -f step4/requirements.txt ]]; then
    "$PYTHON_BIN" -m pip install -r step4/requirements.txt
  fi
  if [[ -f step5/requirements.txt ]]; then
    "$PYTHON_BIN" -m pip install -r step5/requirements.txt
  fi
  "$PYTHON_BIN" -m pip install python-dotenv

  PLAYWRIGHT_BROWSERS_PATH="$PLAYWRIGHT_DIR" "$PYTHON_BIN" -m playwright install chromium

  NPM_BIN="$(resolve_npm)"
  (cd "$STEP3_ROOT" && "$NPM_BIN" install)
  (cd "$FRONTEND_ROOT" && "$NPM_BIN" install)
}

run_help_checks() {
  activate_runtime_python
  echo "[remote-test] help: checking entrypoints"
  "$PYTHON_BIN" step/run_local_pipeline.py --help
  "$PYTHON_BIN" step/assemble_artifacts.py --help
  "$PYTHON_BIN" step1/scripts/run_local_only.py --help >/dev/null 2>&1 || true
  "$PYTHON_BIN" step2/scripts/run_agent_pipeline.py >/dev/null 2>&1 || true
}

run_core() {
  activate_runtime_python
  echo "[remote-test] core: running step1 local-only"
  (cd "$STEP1_ROOT" && "$PYTHON_BIN" scripts/run_local_only.py)

  echo "[remote-test] core: verifying step2 input"
  (cd "$STEP2_ROOT" && PIPELINE_SYNC_FROM_COS=0 PIPELINE_REPORTS_DIR=../step1/reports "$PYTHON_BIN" scripts/verify_structured_data.py)

  echo "[remote-test] core: running step2 pipeline"
  (cd "$STEP2_ROOT" && PIPELINE_SYNC_FROM_COS=0 PIPELINE_REPORTS_DIR=../step1/reports "$PYTHON_BIN" scripts/run_agent_pipeline.py)

  echo "[remote-test] core: done"
}

run_step3() {
  activate_runtime_python
  NODE_BIN="$(resolve_node)"
  if [[ ! -d "$STEP3_ROOT/node_modules" ]]; then
    NPM_BIN="$(resolve_npm)"
    echo "[remote-test] step3: installing npm dependencies"
    (cd "$STEP3_ROOT" && "$NPM_BIN" install)
  fi

  local readable_report="$STEP2_ROOT/outputs/final_reports/latest_readable.txt"
  if [[ ! -f "$readable_report" ]]; then
    echo "missing step2 readable report: $readable_report" >&2
    exit 1
  fi

  cp "$readable_report" "$STEP3_ROOT/input.txt"
  echo "[remote-test] step3: generating images"
  (cd "$STEP3_ROOT" && "$NODE_BIN" src/generate.js --text-file input.txt)
}

run_assemble() {
  activate_runtime_python
  echo "[remote-test] assemble: preparing final artifacts"
  "$PYTHON_BIN" step/assemble_artifacts.py
}

run_full() {
  run_core
  run_step3
  run_assemble
  echo "[remote-test] full: done"
}

build_frontend() {
  NPM_BIN="${NPM_BIN:-$(resolve_npm)}"
  echo "[remote-test] frontend: building dist"
  (cd "$FRONTEND_ROOT" && "$NPM_BIN" install && "$NPM_BIN" run build)
  if [[ ! -f "$FRONTEND_ROOT/dist/index.html" ]]; then
    echo "frontend build output missing: $FRONTEND_ROOT/dist/index.html" >&2
    exit 1
  fi
}

is_web_running() {
  if [[ ! -f "$PID_FILE" ]]; then
    return 1
  fi

  local pid
  pid="$(cat "$PID_FILE")"
  [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null
}

find_web_pids() {
  pgrep -f "uvicorn app.main:app --host .* --port ${WEB_PORT}" || true
}

probe_web_host() {
  case "$WEB_HOST" in
    0.0.0.0|::|\*)
      echo "127.0.0.1"
      ;;
    *)
      echo "$WEB_HOST"
      ;;
  esac
}

http_probe() {
  local path="$1"
  local label="$2"
  local probe_host
  probe_host="$(probe_web_host)"
  activate_runtime_python
  "$PYTHON_BIN" - "$path" "$label" "$probe_host" "$WEB_PORT" <<'PY'
import sys
import urllib.request

path = sys.argv[1]
label = sys.argv[2]
probe_host = sys.argv[3]
probe_port = sys.argv[4]
url = f"http://{probe_host}:{probe_port}{path}"

with urllib.request.urlopen(url, timeout=15) as response:
    body = response.read(256).decode("utf-8", errors="replace")
    print(f"[remote-test] {label}: status={response.status} bytes={len(body)} url={url}")
PY
}

print_status() {
  if is_web_running; then
    local pid
    pid="$(cat "$PID_FILE")"
    echo "[remote-test] web: running pid=$pid log=$WEB_LOG"
  else
    echo "[remote-test] web: not running"
    return 1
  fi

  http_probe "/" "home"
  http_probe "/admin/readiness" "readiness"
}

stop_web() {
  local pids=()
  if is_web_running; then
    pids+=("$(cat "$PID_FILE")")
  fi

  while IFS= read -r pid; do
    if [[ -n "$pid" ]]; then
      pids+=("$pid")
    fi
  done < <(find_web_pids)

  if [[ ${#pids[@]} -eq 0 ]]; then
    rm -f "$PID_FILE"
    echo "[remote-test] web: no running process"
    return 0
  fi

  local unique_pids
  unique_pids="$(printf '%s\n' "${pids[@]}" | awk 'NF && !seen[$0]++')"

  while IFS= read -r pid; do
    [[ -z "$pid" ]] && continue
    echo "[remote-test] web: stopping pid=$pid"
    kill "$pid" 2>/dev/null || true
  done <<< "$unique_pids"

  local attempt
  for attempt in 1 2 3 4 5 6 7 8 9 10; do
    local still_running=""
    while IFS= read -r pid; do
      [[ -z "$pid" ]] && continue
      if kill -0 "$pid" 2>/dev/null; then
        still_running="1"
      fi
    done <<< "$unique_pids"
    if [[ -z "$still_running" ]]; then
      break
    fi
    sleep 1
  done

  while IFS= read -r pid; do
    [[ -z "$pid" ]] && continue
    if kill -0 "$pid" 2>/dev/null; then
      kill -9 "$pid" 2>/dev/null || true
    fi
  done <<< "$unique_pids"

  rm -f "$PID_FILE"
}

start_web() {
  activate_runtime_python
  ensure_runtime_dirs

  if [[ ! -f "$FRONTEND_ROOT/dist/index.html" ]]; then
    build_frontend
  fi

  stop_web >/dev/null 2>&1 || true

  echo "[remote-test] web: starting step1 uvicorn"
  (
    cd "$STEP1_ROOT"
    env PLAYWRIGHT_BROWSERS_PATH="$PLAYWRIGHT_DIR" nohup "$PYTHON_BIN" -m uvicorn app.main:app --host "$WEB_HOST" --port "$WEB_PORT" >"$WEB_LOG" 2>&1 &
    echo $! >"$PID_FILE"
  )

  sleep 5

  if ! is_web_running; then
    echo "[remote-test] web: failed to start, recent log:" >&2
    tail -n 80 "$WEB_LOG" >&2 || true
    exit 1
  fi

  echo "[remote-test] web: bound to ${WEB_HOST}:${WEB_PORT}"
  print_status
}

run_pipeline() {
  run_full
}

web_deploy() {
  if [[ "$INSTALL_DEPS" == "1" ]]; then
    echo "[remote-test] web-deploy: installing dependencies"
    bootstrap
  fi
  build_frontend
  start_web
}

deploy_full() {
  web_deploy
  run_pipeline
  http_probe "/api/frontend/dates" "dates-api"
  echo "[remote-test] deploy-full: done"
}

echo "[remote-test] mode=$MODE"
activate_runtime_python
echo "[remote-test] python=$PYTHON_BIN"
echo "[remote-test] cwd=$(pwd)"

if [[ "$INSTALL_DEPS" == "1" ]]; then
  case "$MODE" in
    core|step3|assemble|full|build-frontend|start-web|run-pipeline)
      echo "[remote-test] installing dependencies"
      bootstrap
      ;;
  esac
fi

case "$MODE" in
  help)
    run_help_checks
    ;;
  bootstrap)
    bootstrap
    ;;
  core)
    run_core
    ;;
  step3)
    run_step3
    ;;
  assemble)
    run_assemble
    ;;
  full)
    run_full
    ;;
  build-frontend)
    build_frontend
    ;;
  start-web)
    start_web
    ;;
  stop-web)
    stop_web
    ;;
  status)
    print_status
    ;;
  run-pipeline)
    run_pipeline
    ;;
  web-deploy)
    web_deploy
    ;;
  deploy-full)
    deploy_full
    ;;
  *)
    echo "unknown mode: $MODE" >&2
    exit 2
    ;;
esac