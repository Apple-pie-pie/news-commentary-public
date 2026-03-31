# AutoDL 云端自动化快速开始

5 步完成云端自动分析部署 → 每天自动生成报告 → 报告上传腾讯云 → 关闭实例节省成本

---

## 第一次设置（约 30 分钟）

### 步骤 1: 在 AutoDL 创建实例

1. 登录 [AutoDL 控制台](https://www.autodl.com/)
2. 创建实例:
   - GPU: RTX A5000 24G 或更高
   - 系统: Ubuntu 22.04
   - 环境: Miniconda Python 3.12
3. 启动实例，获取 SSH 地址（例：`your-instance-ip:22`）

---

### 步骤 2: 上传代码到 AutoDL

**本地运行：**
```bash
cd <your-local-project-path>

# 打包代码
tar -czf xinwenzaocan.tar.gz --exclude=data --exclude=.git --exclude=__pycache__ .

# 上传到 AutoDL
scp -P <port> xinwenzaocan.tar.gz <user>@<your-instance-ip>:~/autodl-tmp/
```

**在 AutoDL 服务器上：**
```bash
ssh -p <port> <user>@<your-instance-ip>

export PROJECT_ROOT="${PROJECT_ROOT:-$HOME/autodl-tmp/your-project}"
cd ~/autodl-tmp
tar -xzf xinwenzaocan.tar.gz
cd "$PROJECT_ROOT"
```

---

### 步骤 3: 配置凭证（重要！）

编辑 `config/secrets.yaml`：

```yaml
# 腾讯云存储配置（必须）
tencent:
  secret_id: "your-secret-id-here"
  secret_key: "your-secret-key-here"
  region: "ap-guangzhou"
  bucket: "your-bucket-name"

# 模型路径（已预设）
models:
  bge_path: "Alibaba-NLP/gte-Qwen2-7B-instruct"
  reranker_path: "BAAI/bge-reranker-v2-gemma"
  qwen_path: "Qwen/Qwen2.5-72B-Instruct"

# 邮件配置（可选）
mail:
  default_recipients:
    - your-email@example.com
```

---

### 步骤 4: 下载模型（首次，约 20 分钟）

```bash
# 安装依赖
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 下载所有模型（~170GB）
bash scripts/autodl_setup_a5000.sh
```

**等待下载完成后，验证：**
```bash
ls data/models/
# 应该看到: gte-Qwen2-7B-instruct, bge-reranker-v2-gemma, Qwen2.5-72B-Instruct
```

---

### 步骤 5: 保存虚拟机快照

**在 AutoDL 控制台操作：**
1. 进入 "我的实例"
2. 点击 "更多" → "保存镜像"
3. 镜像名称: `xinwenzaocan-v1`
4. 等待 10-15 分钟保存完成

✅ **现在模型永久保存了！下次启动实例无需重新下载**

---

## 启用定时任务（1 分钟）

### 在 AutoDL 服务器上运行：

```bash
export PROJECT_ROOT="${PROJECT_ROOT:-$HOME/autodl-tmp/your-project}"
cd "$PROJECT_ROOT"

# 一键启用定时任务（每天 04:00 北京时间）
bash scripts/cron_setup.sh
```

**输出示例：**
```
========================================
[成功] cron 定时任务设置完成
========================================
执行时间: 每天 20:00 UTC (北京时间 04:00)
日志文件: /var/log/xinwenzaocan_cron.log
```

---

## 验证工作流程

### 手动运行一次（测试）

```bash
export PROJECT_ROOT="${PROJECT_ROOT:-$HOME/autodl-tmp/your-project}"
cd "$PROJECT_ROOT"

# 测试运行（6小时数据，每源3条）
PYTHONPATH=. python scripts/run_sample_preview.py \
  --window-hours 6 \
  --max-per-source 3 \
  --skip-cos-upload

# 查看报告
cat reports/latest.html
```

### 查看定时任务状态

```bash
# 查看 cron 配置
crontab -l

# 查看执行日志
tail -f /var/log/xinwenzaocan_cron.log
```

---

## 每日自动运行流程

```
04:00 北京时间
    ↓ cron 自动触发
启动分析管道
    ↓ 使用本地模型（从虚拟机快照加载）
抓取 → 翻译 → 聚类 → 生成报告
    ↓
上传到腾讯云 COS
    ├─ reports/2026/03/10/latest.html
    ├─ reports/2026/03/10/result-abc123.json
    └─ backups/2026/03/10/news_hub_20260310.db
    ↓
发送邮件通知（可选）
    ↓
等待 30 秒
    ↓
关闭实例（停止计费）✓
```

---

## 访问报告

### 方式 1: 从腾讯云 COS 下载

```bash
# 安装 coscmd
pip install coscmd

# 配置
coscmd config -a <SecretId> -s <SecretKey> -b <BucketName> -r ap-guangzhou

# 下载最新报告
coscmd download reports/2026/03/10/latest.html ./latest.html
```

### 方式 2: 通过 Python SDK

```python
from qcloud_cos import CosConfig, CosS3Client

config = CosConfig(Region='ap-guangzhou', SecretId='xxx', SecretKey='xxx')
client = CosS3Client(config)

response = client.get_object(
    Bucket='your-bucket',
    Key='reports/2026/03/10/latest.html'
)
html = response['Body'].read().decode('utf-8')
```

### 方式 3: 启动临时服务器（调试）

```bash
# SSH 连接到 AutoDL
ssh -p <port> <user>@<your-instance-ip>

export PROJECT_ROOT="${PROJECT_ROOT:-$HOME/autodl-tmp/your-project}"
cd "$PROJECT_ROOT"

# 启动 Web 服务器
PYTHONPATH=. python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# 本地浏览器打开
# http://<your-instance-ip>:8000/report/latest
```

---

## 故障排查

### 查看执行日志

```bash
# 最近 100 行日志
tail -100 /var/log/xinwenzaocan_cron.log

# 实时监控
tail -f /var/log/xinwenzaocan_cron.log

# 查看云上传部分
grep "云存储" /var/log/xinwenzaocan_cron.log
```

### 验证云存储上传

```bash
# 查看最后一次上传结果
tail /var/log/xinwenzaocan_cron.log | grep "✓"

# 应该看到：
#   ✓ reports/latest.html → cos://your-bucket/reports/2026/03/10/latest.html
#   ✓ data/runtime_cache/last_run_result.json → ...
#   ✓ backups/news_hub_20260310.db → ...
```

### 验证定时任务

```bash
# 查看 cron 任务
crontab -l

# 查看系统 cron 日志
grep CRON /var/log/syslog | tail -20
```

### 手动测试云上传

```bash
export PROJECT_ROOT="${PROJECT_ROOT:-$HOME/autodl-tmp/your-project}"
cd "$PROJECT_ROOT"

# 手动运行完整流程（含云上传）
PYTHONPATH=. python -m scripts.run_daily \
  --with-backup \
  --allow-dry-run

# 查看输出中的 "云存储" 部分
```

---

## 卸载定时任务

```bash
bash scripts/cron_setup.sh --uninstall
```

---

## 成本总结

| 项目 | 规格 | 月成本 |
|-----|-----|-------|
| **GPU 计算** | 每天 5min × 30天 | ¥7.50 |
| **虚拟机快照** | 200GB（模型） | ¥24.00 |
| **腾讯云 COS** | 5GB（报告+备份） | ¥1.00 |
| **总计** | - | **¥32.50/月** |

**对比全天开机（¥2,160/月）节省 98.5%** 🎉

---

## 下一步

- ✅ 定时任务已启用
- ✅ 模型保存在虚拟机快照
- ✅ 报告自动上传腾讯云
- ✅ 实例自动关闭节省成本

每天 16:00 自动生成报告，你只需要：
1. 登录腾讯云 COS
2. 下载 `reports/YYYY/MM/DD/latest.html`
3. 在浏览器打开查看

或者配置邮件通知，直接收到报告！
