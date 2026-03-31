# Internal Runbook

本文件是内部使用文档，只说明如何安全使用当前仓库，不记录任何真实密钥、真实邮箱、真实主机地址或个人路径。

## 1. 使用前准备

### 1.1 安装依赖

在仓库根目录准备 Python 虚拟环境：

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r step1/requirements.txt
pip install -r step2/requirements.txt
pip install -r step5/requirements.txt
```

安装前端和 step3 依赖：

```powershell
cd frontend
npm install
cd ..

cd step3
npm install
cd ..
```

### 1.2 创建本地私密配置

仓库内只保留模板文件。首次使用时：

```powershell
Copy-Item step0/secrets.env.example step0/secrets.env
```

然后只在本地 `step0/secrets.env` 中填写你自己的值。常见字段包括：

1. DeepSeek 或 Hugging Face 相关密钥
2. SMTP 账号、授权码、发件人与收件人
3. step1 管理账号、Graph、Outlook、TuShare、模型路径
4. step5 使用的 COS 凭据与桶名

不要把填好后的 `step0/secrets.env` 提交到 Git、聊天记录、截图或共享压缩包。

## 2. 本地运行

### 2.1 运行完整流水线

```powershell
python step/run_local_pipeline.py
```

常用附加参数：

```powershell
python step/run_local_pipeline.py --date 2026-03-30
python step/run_local_pipeline.py --send-email
python step/run_local_pipeline.py --upload-cos
```

### 2.2 启动 Web 界面

先构建前端：

```powershell
cd frontend
npm run build
cd ..
```

再启动后端：

```powershell
cd step1
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

常用地址：

1. 首页：http://127.0.0.1:8000/
2. 手动操作页：http://127.0.0.1:8000/ops
3. 最新报告：http://127.0.0.1:8000/report/latest
4. 就绪状态：http://127.0.0.1:8000/admin/readiness

## 3. 结果位置

完整流水线的统一产物目录是 `step/artifacts/latest`，重点关注：

1. `step/artifacts/latest/news_digest.md`
2. `step/artifacts/latest/final_analysis_report.md`
3. `step/artifacts/latest/images/`

如果只检查 step1 本地结果，可看 `step1/reports/`。如果只检查 step2 深度分析输出，可看 `step2/outputs/`。

## 4. 邮件与 COS

### 4.1 邮件发送

邮件发送依赖本地 `step0/secrets.env` 中的 SMTP 字段。准备完成后可执行：

```powershell
python step/run_local_pipeline.py --send-email
```

或单独执行：

```powershell
python step4/send_report_email.py
```

### 4.2 COS 上传

COS 上传依赖本地 `step0/secrets.env` 中的 `COS_SECRET_ID`、`COS_SECRET_KEY`、`COS_REGION`、`COS_BUCKET` 等字段。准备完成后可执行：

```powershell
python step/run_local_pipeline.py --upload-cos
```

或单独执行：

```powershell
python step5/upload_to_cos.py
```

## 5. 远程使用

远程相关脚本已去除默认主机信息。调用时必须显式传入自己的主机、端口、用户和远程基目录，例如：

```powershell
powershell -ExecutionPolicy Bypass -File .\remote-tests\run_remote_smoke.ps1 -Mode help -HostName your.server.example -Port 22 -User deploy -RemoteBaseDir ~/autodl-tmp
```

如果只需要开 shell 或预览隧道：

```powershell
powershell -ExecutionPolicy Bypass -File .\remote-tests\open_remote_shell.ps1 -HostName your.server.example -Port 22 -User deploy
powershell -ExecutionPolicy Bypass -File .\remote-tests\open_remote_preview.ps1 -HostName your.server.example -Port 22 -User deploy
```

## 6. 日常检查

每天或每次运行后建议检查：

1. `step/artifacts/latest` 是否生成摘要、终稿和图片
2. `step1/data/logs/app.log` 是否有明显报错
3. `step1/data/runtime_cache/last_mail_body.html` 是否在邮件模式下更新
4. `step5/outputs/latest_upload.json` 是否在上传模式下生成

## 7. 常见问题

### 7.1 页面打不开

先确认后端是否已经启动在 `127.0.0.1:8000`，并确认前端已经构建为 `frontend/dist`。

### 7.2 没有终稿或图片

优先检查 step2 是否成功执行，以及 step3 依赖是否安装完成。

### 7.3 邮件发送失败

优先检查本地 `step0/secrets.env` 中的 SMTP 配置是否完整，并确认使用的是授权码而不是网页登录密码。

### 7.4 COS 上传失败

优先检查本地 `step0/secrets.env` 中的 COS 字段是否填写完整，桶名是否是完整桶名。

### 7.5 远程脚本报 HostName 或 User 缺失

这是预期行为。当前脚本故意不再内置真实服务器信息，必须由调用者显式传参。

## 8. 分享前检查

在共享仓库、打包目录、截图或日志之前，至少确认以下几点：

1. 本地 `step0/secrets.env` 未被打包或提交
2. 文档和脚本里没有真实主机名、公网 IP、个人邮箱和 root 专属路径
3. 截图或终端输出中没有密钥、邮箱授权码、对象存储凭据
