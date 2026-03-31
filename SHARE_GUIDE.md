# 分享指南

这个仓库现在可以直接分享，但分享出去的内容只应包含代码、模板和文档，不应包含你的本地私密配置和运行痕迹。

## 1. 接收者如何使用

1. 先阅读 [step1/README_RUNBOOK.md](step1/README_RUNBOOK.md)。
2. 根据 [step0/secrets.env.example](step0/secrets.env.example) 创建本地 `step0/secrets.env`。
3. 只在本地填写自己的密钥、邮箱、模型路径和对象存储配置。
4. 按 Runbook 中的步骤安装依赖并启动项目。

## 2. 分享前必须做的事

分享前先执行：

```powershell
python share_preflight.py
```

只有看到 `PASS`，才表示当前仓库目录适合直接分享。

## 3. 不要附带这些内容

不要分享以下本地文件或目录：

1. `step0/secrets.env`
2. `step2/.env`
3. `step3/.env`
4. `step3/.env.remote`
5. `frontend/.env`
6. `.venv/`、`.remote-venv/`
7. `frontend/node_modules/`、`frontend/dist/`、`step3/node_modules/`
8. `step1/data/db/`、`step1/data/cookies/`、`step1/data/logs/`、`step1/data/runtime_cache/`

## 4. 文档分工

1. [README.md](README.md) 只做展示和项目介绍。
2. [step1/README_RUNBOOK.md](step1/README_RUNBOOK.md) 才是实际使用说明。
3. [step0/secrets.env.example](step0/secrets.env.example) 是本地私密配置模板。