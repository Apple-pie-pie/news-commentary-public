# txt_to_picture_and_vidoe - 超详细交付说明

## 0. 这份交付是什么
这是你项目的“可运行精简版交付包”，目标是：
- 保留核心可用代码与文档
- 删除历史同步压缩包和无关噪音
- 将敏感密钥集中到单独文件
- 其它文件全部不出现真实密钥

## 1. 目录结构说明
当前交付目录包含：
- `generate.ps1`：Windows 本地一键流程（DeepSeek + 图像后端）
- `src/generate.js`：Node 实现版本
- `remote_generate_cos.py`：远程机 + COS + Hugging Face 版本
- `run_remote.sh`：远程 Linux 一键执行脚本
- `requirements-remote.txt`：远程 Python 依赖
- `package.json`：Node 依赖与脚本
- `deepseek_prompt.md`：DeepSeek 提示模板（SYSTEM/USER）
- `.env.example`：本地环境变量模板（无真实密钥）
- `.env.remote.example`：远程环境变量模板（已脱敏）
- `REMOTE_RUN.md`：远程运行指南（原始文档）
- `input.sample.txt`：输入文本示例模板
- `../step0/secrets.env.example`：本地私密配置模板

## 1.5 首次使用先安装依赖

建议第一次使用 step3 时，先把你会用到的两类依赖装好，再准备输入和密钥。

### 本地 PowerShell / Node 路径
先安装 Node.js 18+，然后在本目录执行：

```bash
npm install
```

说明：本地这条路径如果使用 Hugging Face Inference API，只会调用远端推理接口，不会在你的 Windows 机器上预下载模型文件。

### 远程机 COS + HF 路径
在远程 Linux 机器的 step3 目录执行：

```bash
pip install -r requirements-remote.txt
```

说明：远程 `remote_generate_cos.py` 在首次执行时会通过 `from_pretrained(...)` 拉取生图模型到本机缓存。如果你不想在正式生成时才下载模型，应该先在远程机提前跑一次同模型，或提前准备对应 Hugging Face 缓存目录/镜像。

这样后面无论走 `generate.ps1`、`npm run generate`，还是 `run_remote.sh`，都不需要在执行过程中临时补装依赖。

## 2. 你应该如何使用这份包

### 2.1 Windows 本地跑通（PowerShell 版本）
1. 在当前目录打开 PowerShell
2. 把 `input.sample.txt` 复制为 `input.txt` 并填入文章
3. 复制 `../step0/secrets.env.example` 为本地 `../step0/secrets.env`，或直接在终端设置环境变量
   - `DEEPSEEK_API_KEY`
   - `IMAGE_BACKEND=hf` 或 `local_a1111`
   - 当 `hf` 时需要 `HF_TOKEN`
4. 执行：
   - `powershell -ExecutionPolicy Bypass -File .\generate.ps1 -TextFile input.txt -Count 6`
5. 输出位置：`outputs/<时间戳>/`

### 2.2 Node 版本跑通
1. 安装 Node.js 18+
2. 确认已完成上面的首次依赖安装
3. 复制 `.env.example` 为 `.env`，填入你自己的密钥或对应环境变量
4. 准备 `input.txt`
5. 执行 `npm run generate -- --text-file input.txt --count 6`

### 2.3 远程机版本（COS + HF）
1. 登录远程机并上传本目录
2. 确认已执行 `pip install -r requirements-remote.txt`
3. `cp .env.remote.example .env.remote`
4. 将你自己的密钥写入 `.env.remote`
5. 执行：`bash run_remote.sh .env.remote`
6. 结果会上传到 COS 指定目录

## 3. 密钥与安全约束
- 真实密钥只保存在本地 `../step0/secrets.env` 或运行时环境变量中
- 其余文件仅允许出现变量名，不允许出现真实值
- 不要将本地 `../step0/secrets.env` 提交到公开仓库
- 建议在云控制台轮换一次历史密钥并更新此文件

## 4. 参数详解（关键配置）

### 4.1 DeepSeek
- `DEEPSEEK_API_KEY`：必填
- `DEEPSEEK_BASE_URL`：默认 `https://api.deepseek.com`
- `DEEPSEEK_MODEL`：默认 `deepseek-chat`

### 4.2 图像后端（本地）
- `IMAGE_BACKEND`：`hf` 或 `local_a1111`
- `HF_TOKEN`：当后端为 `hf` 时通常需要
- `HF_MODEL`：HF 推理模型名
- `A1111_BASE_URL`：本地 SD WebUI API 地址

### 4.3 远程生成
- `HF_MODEL_ID`：默认 `Tongyi-MAI/Z-Image-Turbo`
- `COS_SECRET_ID` / `COS_SECRET_KEY`：COS 鉴权
- `COS_REGION` / `COS_BUCKET`：COS 存储定位
- `COS_INPUT_KEY`：输入文章对象路径
- `COS_OUTPUT_ROOT`：输出根目录
- `PIPELINE_STAGE`：`direct` / `prepare` / `generate`

## 5. 输出产物说明
- 本地：`outputs/<run_id>/prompts.json` + 多张 png
- 远程：COS 中 `最终结果/<run_id>/` 下的 png（以及可选镜像）

## 6. 常见问题快速排查
- DeepSeek 报错：优先检查 `DEEPSEEK_API_KEY`、网络连通性
- HF 报 401/403：检查 `HF_TOKEN` 权限与模型访问权限
- 显存不足：减小 `IMAGE_WIDTH`/`IMAGE_HEIGHT`，降低数量
- COS 上传失败：检查 `COS_SECRET_ID`/`COS_SECRET_KEY`、`COS_BUCKET` 是否带 appid

## 7. 本次整理原则（方便你后续复用）
- 保留核心执行链路：PowerShell、Node、Remote 三条
- 保留核心模板：DeepSeek prompt 模板
- 保留最小可运行配置模板
- 清理历史压缩包与非必要缓存

## 8. 交付核验清单
- [x] 桌面有完整交付目录
- [x] 桌面有对应 zip 压缩包
- [x] README 为超详细版本
- [x] 密钥单独文件存放
- [x] 其他文件无真实密钥
