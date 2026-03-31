#!/usr/bin/env bash
set -euo pipefail

# Setup cron jobs for AutoDL scheduled analysis runs.
# Usage: bash scripts/cron_setup.sh [--hour HH] [--minute MM] [--uninstall]

DEFAULT_PROJECT_DIR="${HOME:-/tmp}/autodl-tmp/your-project"
PROJECT_DIR="${PROJECT_DIR:-$DEFAULT_PROJECT_DIR}"
HOUR="${1:-20}"
MINUTE="${2:-00}"
UNINSTALL="${3:-}"
CRON_LOG="/var/log/xinwenzaocan_cron.log"
CRON_IDENTITY="# xinwenzaocan automated daily analysis"
VENV_DIR="$PROJECT_DIR/.venv"
PYTHON_BIN="$VENV_DIR/bin/python"

# Uninstall mode.
if [ "$UNINSTALL" = "--uninstall" ]; then
  echo "[信息] 卸载 cron 任务..."
  existing=$(crontab -l 2>/dev/null | grep -F "$CRON_IDENTITY" || true)
  if [ -z "$existing" ]; then
    echo "[提示] 没有找到现有的 cron 任务"
    exit 0
  fi
  crontab -l 2>/dev/null | grep -v -F "$CRON_IDENTITY" | crontab -
  echo "[成功] 已删除 cron 任务"
  exit 0
fi

# Parse args for hour and minute.
while [[ $# -gt 0 ]]; do
  case "$1" in
    --hour)
      HOUR="$2"
      shift 2
      ;;
    --minute)
      MINUTE="$2"
      shift 2
      ;;
    --uninstall)
      UNINSTALL="--uninstall"
      shift
      ;;
    *)
      echo "未知参数: $1"
      exit 1
      ;;
  esac
done

echo "[检查] 项目目录: $PROJECT_DIR"
if [ ! -d "$PROJECT_DIR" ]; then
  echo "[错误] 项目目录不存在: $PROJECT_DIR"
  exit 1
fi

echo "[检查] Python 环境: $PYTHON_BIN"
if [ ! -x "$PYTHON_BIN" ]; then
  echo "[错误] Python 环境不存在: $PYTHON_BIN"
  exit 1
fi

# Setup sudoers for passwordless shutdown.
echo "[配置] sudoers 无密码关闭..."
sudo tee /etc/sudoers.d/xinwenzaocan_shutdown > /dev/null << 'EOF'
# Allow xinwenzaocan to shutdown without password
%root ALL=(ALL) NOPASSWD: /sbin/shutdown

EOF
sudo chmod 0440 /etc/sudoers.d/xinwenzaocan_shutdown
echo "[成功] sudoers 已配置"

# Remove existing cron jobs for xinwenzaocan.
echo "[检查] 现有的 cron 任务..."
existing=$(crontab -l 2>/dev/null | grep -F "$CRON_IDENTITY" || true)
if [ -n "$existing" ]; then
  echo "[清理] 删除旧的 cron 任务..."
  crontab -l 2>/dev/null | grep -v -F "$CRON_IDENTITY" | crontab -
fi

# Create new cron job.
CRON_JOB="$MINUTE $HOUR * * * cd $PROJECT_DIR && SHUTDOWN_AFTER=1 PYTHONPATH=$PROJECT_DIR /usr/bin/bash scripts/autodl_run_once.sh >> $CRON_LOG 2>&1 $CRON_IDENTITY"

echo "[添加] 新 cron 任务: 每天 $HOUR:$MINUTE"
(crontab -l 2>/dev/null || true; echo "$CRON_JOB") | crontab -

# Create log file if it doesn't exist.
if [ ! -f "$CRON_LOG" ]; then
  sudo touch "$CRON_LOG"
  sudo chmod 0666 "$CRON_LOG"
fi

echo ""
echo "========================================"
echo "[成功] cron 定时任务设置完成"
echo "========================================"
echo "执行时间: 每天 $HOUR:$MINUTE UTC"
echo "日志文件: $CRON_LOG"
echo ""
echo "验证 cron 任务:"
echo "  crontab -l"
echo ""
echo "查看执行日志:"
echo "  tail -f $CRON_LOG"
echo ""
echo "卸载定时任务:"
echo "  bash $PROJECT_DIR/scripts/cron_setup.sh --uninstall"
echo "========================================"
