#!/usr/bin/env bash
set -euo pipefail

# Usage:
#   bash run_remote.sh /path/to/.env.remote
# If no argument is provided, it defaults to ./.env.remote

ENV_FILE="${1:-.env.remote}"
if [[ ! -f "$ENV_FILE" ]]; then
  echo "Env file not found: $ENV_FILE"
  exit 1
fi

# Normalize CRLF to LF so env files edited on Windows can be sourced on Linux.
ENV_FILE_LF="$(mktemp)"
trap 'rm -f "$ENV_FILE_LF"' EXIT
sed 's/\r$//' "$ENV_FILE" > "$ENV_FILE_LF"

set -a
source "$ENV_FILE_LF"
set +a

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -U pip
python -m pip install -r requirements-remote.txt

python remote_generate_cos.py
