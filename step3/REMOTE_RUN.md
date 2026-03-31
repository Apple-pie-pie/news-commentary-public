# 远程机运行说明（SSH + Hugging Face + COS）

目标：
- 输入：从 COS 固定第二目录读取 `lasted/lasted.txt`
- 处理：默认 DeepSeek API 直接在程序内生成提示词并出图（不单独落 prompts）
- 输出：最终图片上传到 COS 第一目录 `最终结果/YYYYMMDD-HHMMSS-run/`，并额外镜像一份到 `COS_INPUT_KEY` 同目录
- 中间结果：默认不保存；可选 prepare/generate 模式会保存可编辑 prompts 文件

## 1. 登录远程机

```bash
ssh -p <port> <user>@<your-server-ip>
```

## 2. 准备代码

把当前目录代码上传到远程机（或在远程机 git clone）。

## 3. 准备环境变量

```bash
cp .env.remote.example .env.remote
vi .env.remote
```

你至少需要填写：
- DEEPSEEK_API_KEY
- COS_SECRET_ID
- COS_SECRET_KEY
- COS_REGION
- COS_BUCKET
- COS_INPUT_KEY（默认 `lasted/lasted.txt`）
- COS_OUTPUT_ROOT（默认 `最终结果`）

关键点：
- HF_MODEL_ID 默认是 Tongyi-MAI/Z-Image-Turbo
- HF_TOKEN 为可选（公开模型可不填）
- DeepSeek 的系统提示词和用户模板固定从 `deepseek_prompt.md` 读取（不支持环境变量切换）
- 远程机地址、账号和部署目录请使用你自己的实际值，不要把真实主机信息写回仓库文档。

## 4. 默认一键（提示词在程序里）

```bash
bash run_remote.sh .env.remote
```

先确保 `.env.remote` 中：
- `PIPELINE_STAGE=direct`
- `RUN_TIMEZONE=Asia/Shanghai`
- 如果你需要和别的程序完全同一批次目录，手动指定 `RUN_ID=20260313-120000-run`

执行后会直接上传图片到：
- `cos://bucket/最终结果/<RUN_ID>/gen_*.png`
- `cos://bucket/<COS_INPUT_KEY 所在目录>/<RUN_ID>_gen_*.png`

可选开关：
- `MIRROR_TO_INPUT_DIR=1`（默认开启）
- `MIRROR_TO_INPUT_DIR=0`（关闭同目录镜像）

## 5. 可选两阶段（你要手改 prompts 时）

第一步：
- `PIPELINE_STAGE=prepare`
- 运行后拿到 `prompts_key`

第二步：
- `PIPELINE_STAGE=generate`
- `COS_PROMPTS_KEY=最终结果/YYYYMMDD-HHMMSS-run/prompts_editable.json`
- 再执行一次

## 6. 时间目录一致性

- `YYYYMMDD-HHMMSS-run` 来自 `RUN_TIMEZONE` 时区当前时间（默认 Asia/Shanghai）
- 你可手动固定 `RUN_ID`，保证和前一个程序完全一致

## 7. 你这个需求对应的行为保证

- 模型从 Hugging Face 在远程机下载并缓存
- 输入 md 固定从 `lasted/lasted.txt` 读取
- DeepSeek 通过 API 生成可编辑提示词 JSON
- 最终 PNG 上传到 `最终结果/<run_id>/`
- 仅提示词 JSON 和最终 PNG 存在 COS

## 8. 常见问题

1. 显存不足
- 降低 IMAGE_WIDTH 和 IMAGE_HEIGHT（如 768）
- 降低 IMAGE_COUNT（先 3 张测试）

2. 模型下载慢
- 确认远程机可访问 huggingface.co
- 如果模型公开，HF_TOKEN 可留空
- 如果模型受限，补充 HF_TOKEN

3. COS 权限错误
- 检查 COS_SECRET_ID/COS_SECRET_KEY
- 检查 COS_BUCKET 名是否带 appid（例如 bucket-125xxxx）
