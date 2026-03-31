# AutoDL 定时自动分析部署指南

本指南说明如何在腾讯云 AutoDL 实例上部署**每日自动分析 → 生成报告 → 自动关闭实例**的完整流程。

## 原理

```
[每天早上 4:00 北京时间 (UTC 20:00)]
    ↓ cron 触发
[运行分析管道] → 获取新闻 → 翻译 → 聚类 → 生成报告
    ↓
[报告邮件发送] 到指定收件人
    ↓
[等待 30 秒]
    ↓
[自动关闭实例] → 节省成本，只在需要时计费 ✓
```

**优势：**
- 本地无需开机，自动生成报告
- 分析完成立即关机，只付费分析时间
- 可选邮件通知，随时查看最新报告

---

## 部署步骤

### 0️⃣ **准备工作：保存模型到虚拟机快照**

在首次下载完模型后，保存 AutoDL 实例快照，避免每次重新下载。

```bash
# 1. 下载所有模型（首次）
bash scripts/autodl_setup_a5000.sh

# 2. 在 AutoDL 控制台 → 保存实例快照
#    快照名称：xinwenzaocan-models-v1
#    快照保存后，模型永久保存在虚拟机中
```

**✨ 优势：**
- 模型保存在虚拟机快照（不占用数据盘）
- 每次启动实例直接使用，无需重新下载
- 报告和数据自动上传腾讯云 COS
- 关闭实例后数据不丢失

---

### 1️⃣ SSH 连接到 AutoDL 实例

```bash
ssh -p 23 root@您的实例IP
# 例: ssh -p <port> <user>@<your-instance-ip>
```

### 2️⃣ 进入项目目录

```bash
export PROJECT_ROOT="${PROJECT_ROOT:-$HOME/autodl-tmp/your-project}"
cd "$PROJECT_ROOT"
# 或您的实际项目路径
```

### 3️⃣ 设置定时任务

```bash
# 每天 04:00 北京时间执行（即 UTC 20:00）
bash scripts/cron_setup.sh

# 或自定义时间（例如每天 8:30 UTC）
bash scripts/cron_setup.sh --hour 08 --minute 30
```

**输出示例：**
```
========================================
[成功] cron 定时任务设置完成
========================================
执行时间: 每天 20:00 UTC (北京时间 04:00)
日志文件: /var/log/xinwenzaocan_cron.log
```

### 4️⃣ 验证配置

```bash
# 查看 cron 任务列表
crontab -l

# 输出应该包含类似：
# 00 20 * * * cd $PROJECT_ROOT && SHUTDOWN_AFTER=1 ... # project automated daily analysis
```

### 5️⃣ 配置云存储（腾讯云 COS）

确保 `config/secrets.yaml` 中已配置腾讯云凭证：

```yaml
tencent:
  secret_id: "your-secret-id"
  secret_key: "your-secret-key"
  region: "ap-guangzhou"
  bucket: "your-bucket-name"
```

每次运行完成后，会自动上传：
- ✅ `reports/latest.html` → 腾讯云 COS
- ✅ `last_run_result.json` → 腾讯云 COS
- ✅ 数据库备份 → 腾讯云 COS

**云存储路径规则：**
```
cos://your-bucket/
├── reports/
│   └── 2026/03/10/
│       ├── latest.html
│       └── result-abc123.json
└── backups/
    └── 2026/03/10/
        └── news_hub_20260310_083045.db
```

### 6️⃣ 配置邮件通知（可选）

编辑 `config/secrets.yaml`，确保邮件配置完整：

```yaml
mail:
  default_recipients:
    - your-email@example.com
  smtp_enabled: true
  
  # 如果使用 Outlook/M365
  outlook:
    client_id: "xxx"
    client_secret: "xxx"
    tenant_id: "xxx"
    account_email: "xxx"
    # 或 IMAP 方式...
```

### 7️⃣ 测试运行（可选）

手动执行一次看是否正常：

```bash
# 不关闭实例的测试
SHUTDOWN_AFTER=0 bash scripts/autodl_run_once.sh

# 检查结果
cat data/runtime_cache/last_run_result.json
```

---

## 日志查看

### 实时查看执行日志

```bash
# Monitor live logs
tail -f /var/log/xinwenzaocan_cron.log
```

### 查看最近 100 条日志

```bash
tail -100 /var/log/xinwenzaocan_cron.log
```

### 查看 cron 本身的执行日志（系统级）

```bash
# Ubuntu/Debian
grep CRON /var/log/syslog | tail -20

# CentOS/RHEL
grep CRON /var/log/cron | tail -20
```

---

## 🔄 虚拟机快照 + 云存储架构

### 存储策略

| 内容 | 存储位置 | 持久化方式 | 优势 |
|------|---------|----------|------|
| **模型文件** (170GB) | AutoDL 虚拟机快照 | 实例快照保存 | ✅ 不用每次下载<br>✅ 启动立即可用 |
| **报告文件** (HTML) | 腾讯云 COS | 每次运行自动上传 | ✅ 实例关闭后数据不丢失<br>✅ 随时远程访问 |
| **数据库备份** (.db) | 腾讯云 COS | 每次运行自动上传 | ✅ 历史数据永久保存<br>✅ 可恢复分析 |
| **运行日志** (.log) | AutoDL 虚拟机 + COS | 本地 + 云端双备份 | ✅ 故障排查方便 |

### 工作流程

```
[启动实例] 
    ↓ 从快照恢复（模型已在虚拟机内）
[运行分析] → 使用本地模型（无需下载）
    ↓
[生成报告] → reports/latest.html
    ↓
[上传云存储] → cos://bucket/reports/2026/03/10/latest.html
    ↓
[关闭实例] → 虚拟机数据清空，但云存储保留报告 ✓
```

### 如何保存虚拟机快照

1. **首次部署完成后**（模型下载完毕）
   ```bash
   # 在 AutoDL 服务器上验证模型存在
   ls data/models/
   # 应该看到: gte-Qwen2-7B-instruct, bge-reranker-v2-gemma, Qwen2.5-72B-Instruct
   ```

2. **在 AutoDL 控制台操作**
   - 进入 "我的实例"
   - 点击实例右侧 "更多" → "保存镜像"
   - 镜像名称：`xinwenzaocan-with-models`
   - 保存时间：约 10-15 分钟（根据磁盘大小）

3. **下次使用**
   - 创建新实例时，选择 "自定义镜像"
   - 选择 `xinwenzaocan-with-models`
   - 启动后模型已存在，无需重新下载

### 成本优化

| 方案 | 每月成本估算 |
|------|------------|
| ❌ **每次重下模型** | 下载时间 30min × 30天 = 15小时 × ¥3/小时 = **¥45** |
| ✅ **虚拟机快照** | 快照存储 200GB × ¥0.12/GB/月 = **¥24** |
| ✅ **云存储(COS)** | 报告+备份 5GB × ¥0.099/GB/月 = **¥0.50** |

**总结：使用快照 + 云存储，节省 ¥20+/月** 🎉

---

## 报告存储规范（便于自动调用）

每日分析完成后，报告按照固定规律保存，便于后续自动调用或集成。

### 本地存储（虚拟机内）

| 文件 | 用途 | 更新频率 |
|------|------|--------|
| `reports/latest.html` | 最新报告（HTML格式） | 每次运行覆盖 |
| `reports/YYYY-MM-DD.html` | 日期档案（HTML格式）| 每天一个 |
| `data/runtime_cache/last_run_result.json` | 最后一次运行结果（JSON格式） | 每次运行覆盖 |

### 云存储（腾讯云 COS）

| 云端路径 | 本地对应 | 更新规则 |
|---------|---------|---------|
| `reports/YYYY/MM/DD/latest.html` | `reports/latest.html` | 每天归档 |
| `reports/YYYY/MM/DD/result-{run_id}.json` | `last_run_result.json` | 每次运行归档 |
| `backups/YYYY/MM/DD/{timestamp}.db` | `backups/*.db` | 每次备份归档 |

### 文件名规范

**HTML 报告文件名**
```
reports/
├── latest.html                    ← 最新报告
├── 2026-03-10.html               ← 2026年3月10日的报告
├── 2026-03-11.html               ← 2026年3月11日的报告
└── ...
```

格式：`YYYY-MM-DD.html`（ISO 8601 日期格式）

**JSON 结果文件名**
```
data/runtime_cache/
└── last_run_result.json          ← 最新运行元数据
```

包含内容：
```json
{
  "run_id": "abc123def456",
  "mode": "live",
  "window_start": "2026-03-10T08:00:00",
  "window_end": "2026-03-11T08:00:00",
  "fetched": 1250,
  "reported": 45,
  "runner": {
    "started_at": "2026-03-11T08:00:00.123456",
    "elapsed_sec": 285.45,
    "readiness": { ... }
  }
}
```

### 自动调用示例

**本地文件访问（虚拟机内）**
```bash
cat reports/latest.html                    # 最新报告
cat reports/2026-03-10.html               # 特定日期报告
cat data/runtime_cache/last_run_result.json  # 最后运行结果
```

**云存储访问（腾讯云 COS）**

使用腾讯云 SDK：
```python
from qcloud_cos import CosConfig, CosS3Client

# 初始化客户端
config = CosConfig(Region='ap-guangzhou', SecretId='xxx', SecretKey='xxx')
client = CosS3Client(config)

# 下载最新报告
response = client.get_object(
    Bucket='your-bucket',
    Key='reports/2026/03/10/latest.html'
)
html_content = response['Body'].read().decode('utf-8')
```

或使用 coscmd 命令行工具：
```bash
# 安装 coscmd
pip install coscmd

# 配置凭证
coscmd config -a <SecretId> -s <SecretKey> -b <BucketName> -r <Region>

# 下载报告
coscmd download reports/2026/03/10/latest.html ./latest.html

# 列出所有报告
coscmd list reports/
```

**HTTP API 访问（如果启动 FastAPI 服务器）**
```bash
curl http://localhost:8000/report/latest
curl http://localhost:8000/report/2026-03-10
curl http://localhost:8000/report/meta/latest
```

### 验证云存储上传

运行完成后，检查日志确认上传成功：

```bash
# 查看最后一次运行日志
tail -100 /var/log/xinwenzaocan_cron.log | grep "云存储"

# 应该看到类似输出：
# [云存储] 开始上传关键文件...
#   ✓ reports/latest.html → cos://your-bucket/reports/2026/03/10/latest.html
#   ✓ data/runtime_cache/last_run_result.json → cos://your-bucket/reports/2026/03/10/result-abc123.json
#   ✓ backups/news_hub_20260310.db → cos://your-bucket/backups/2026/03/10/news_hub_20260310.db
# [云存储] 完成，共上传 3 个文件
```

或在腾讯云控制台查看：
1. 登录 [腾讯云 COS 控制台](https://console.cloud.tencent.com/cos)
2. 进入 Bucket
3. 查看 `reports/` 和 `backups/` 目录

### 后续集成建议

你可以在自己的系统中：

1. **定时读取最新报告**
   ```python
   import json
   with open("data/runtime_cache/last_run_result.json") as f:
       result = json.load(f)
       print(f"本次报告共 {result['reported']} 条新闻")
   ```

2. **按日期获取历史报告**
   ```python
   from pathlib import Path
   reports = sorted(Path("reports").glob("*.html"))
   for report in reports:
       # 处理 report
   ```

3. **通过 API 调用（如果启动 FastAPI 服务器）**
   ```python
   import requests
   resp = requests.get("http://localhost:8000/report/latest")
   html_content = resp.text
   ```

---

配置完毕后，每天在指定时间你会收到邮件，包含：

- 📰 **最新聚类新闻** — 按重要性排序
- 🎯 **点击阅读** — 直接在系统内查看完整内容（不需要外网）
- 📊 **执行时间** — 分析耗时统计
- 💾 **数据库备份** — 自动备份（可选）

---

## 手动控制

### 停止定时任务

```bash
bash scripts/cron_setup.sh --uninstall
```

### 立即运行（不等待定时）

```bash
# 运行并关闭实例
SHUTDOWN_AFTER=1 bash scripts/autodl_run_once.sh

# 或手动运行
PYTHONPATH=. python -m scripts.run_daily \
  --with-backup \
  --shutdown-after
```

### 保持实例开机（不自动关闭）

编辑 crontab：

```bash
crontab -e
```

删除 `SHUTDOWN_AFTER=1` 这一部分，只保留运行命令。

---

## 故障排查

### ❌ "Permission denied" 关闭失败

检查 sudoers 配置：

```bash
cat /etc/sudoers.d/xinwenzaocan_shutdown
```

如果文件不存在或内容有误，重新运行：

```bash
sudo tee /etc/sudoers.d/xinwenzaocan_shutdown > /dev/null << 'EOF'
%root ALL=(ALL) NOPASSWD: /sbin/shutdown
EOF
sudo chmod 0440 /etc/sudoers.d/xinwenzaocan_shutdown
```

### ❌ "cron job did not run"

1. 检查磁盘空间：
   ```bash
   df -h
   ```

2. 检查定时是否正确：
   ```bash
   crontab -l
   ```

3. 检查系统日志：
   ```bash
   journalctl -u cron -n 20  # 或 SystemD 系统
   ```

4. 检查 Python 环境：
   ```bash
  python --version
   ```

### ❌ "邮件未收到"

1. 检查邮件配置：
   ```bash
   grep -A 10 "mail:" config/secrets.yaml
   ```

2. 查看执行日志中的邮件错误：
   ```bash
   grep -i "mail\|smtp\|email" /var/log/xinwenzaocan_cron.log
   ```

---

## 成本估算

假设每日分析耗时 **5 分钟**：

**计算成本（AutoDL）**

| GPU 型号 | 每小时成本 | 每日成本（5min） | 每月成本（30天） |
|---------|-----------|-----------------|-----------------|
| RTX A5000 24G | ¥3.00 | ¥0.25 | ¥7.50 |
| RTX A6000 48G | ¥5.00 | ¥0.42 | ¥12.50 |
| L20 48G | ¥4.50 | ¥0.38 | ¥11.25 |

**存储成本（腾讯云）**

| 项目 | 规格 | 单价 | 月成本 |
|-----|------|-----|-------|
| 虚拟机快照 | 200GB（模型） | ¥0.12/GB | ¥24.00 |
| COS 存储 | 5GB（报告+备份） | ¥0.099/GB | ¥0.50 |
| COS 流量 | 1GB/月（下载） | ¥0.50/GB | ¥0.50 |

**总成本对比**

| 方案 | 月总成本 | 说明 |
|-----|---------|-----|
| ❌ 全天开机 | ¥2,160 | 24小时 × 30天 × ¥3/小时 |
| ✅ 定时关机（无快照） | ¥52.50 | GPU ¥7.50 + 每次下载模型 ¥45 |
| ✅ **快照 + 云存储（推荐）** | **¥32.50** | GPU ¥7.50 + 快照 ¥24 + COS ¥1 |

**节省比例：98.5%** 🎉

---

## 进阶配置

### 每周运行一次（不是每天）

```bash
crontab -e
```

修改行为：
```cron
# 每周一 6:00 运行
00 06 * * 1 cd $PROJECT_ROOT && ...
```

### 多个时间运行

```bash
crontab -e
```

添加多行：
```cron
# 早上 6:00
00 06 * * * cd $PROJECT_ROOT && ...

# 晚上 18:00
00 18 * * * cd $PROJECT_ROOT && ...
```

### 跳过邮件（仅保存报告）

编辑 `config/settings.yaml`：

```yaml
mail:
  smtp_enabled: false  # 禁用 SMTP 发送
```

---

## 重要提示

⚠️ **关闭实例前的缓冲时间**

脚本在关闭前等待 **30 秒**，以便：
- 邮件完全发送
- 数据库备份完成
- 日志写入磁盘

如果你的网络或备份较慢，可修改 `scripts/run_daily.py` 中的等待时间。

---

## 支持

如有问题，检查：
1. `/var/log/xinwenzaocan_cron.log` — 执行日志
2. `data/runtime_cache/last_run_result.json` — 最后一次运行结果
3. `config/settings.yaml` — 运行配置
4. `config/secrets.yaml` — 邮件/云存储凭证

