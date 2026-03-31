# 当前代码留存检查与本地运行手册（Transformers直连HF）

## 1. 结论摘要

当前主流程已经切换为：

- 仅使用 `reports/final/latest.md` 作为输入
- 本地 Transformers 直连 Hugging Face 权重
- 不再依赖 OpenAI 风格 HTTP 推理接口
- 模型从 `configs/models.yaml` 读取
- Agent D 通过 DeepSeek 远程接口写作中文终稿

本文件是“当前版本唯一执行口径”。

## 2. 留存检查结果

### 2.1 已清理项

已从代码主链路清理：

- 旧 `ollama` 命名与调用入口
- `chat/completions` API 调用主路径
- 通过环境变量切模型/切端点的主路径

### 2.2 仍存在但不影响主流程的历史信息

以下文档可能仍包含历史表述，不作为执行依据：

- `README.md`（部分段落可能滞后）
- `docs/09_hf_full_pipeline_playbook.md`（旧路由描述）

以本文件和代码为准。

## 3. 当前配置来源

模型配置位置：

- `configs/models.yaml`

当前模型：

- Agent A: `Nanbeige/Nanbeige4.1-3B`
- Agent B: `bigscience/bloom-7b1`
- Agent C: `tencent/HY-MT1.5-1.8B`
- Agent D: `deepseek-reasoner`

当前温度：

- A: 0.3
- B: 0.6
- C: 0.3
- D: 0.5

DeepSeek 配置来源：

- `DEEPSEEK_API_BASE`
- `DEEPSEEK_API_KEY`

## 4. 输入与校验逻辑（仅MD）

输入加载位置：

- `app/agent_pipeline/loader.py`

输入策略（严格）：

1. 仅 `reports/final/latest.md`

校验脚本：

- `scripts/verify_structured_data.py`

校验同样只接受 Markdown 输入，不再使用 `reports/latest.json`。

## 5. 模型调用链（逐步）

主流程入口：

- `scripts/run_daily_pipeline.py`
- `scripts/run_agent_pipeline.py`
- `app/agent_pipeline/main.py`

执行顺序：

1. 同步输入（COS）
2. 校验输入（Markdown）
3. 主流程分析
4. 上传输出（COS）

主流程分析细节：

1. 读取与标准化新闻
2. 路由后取前 N 条（默认 `PIPELINE_WHOLE_REPORT_ITEMS=100`）
3. 合并成整份报告输入（单条 `ALL_REPORT_YYYYMMDD`）
4. Agent C 先做中->英翻译（A/B输入）
5. Agent A 结构化输出（hot schema）
6. Agent B 结构化输出（novelty schema）
7. A/B 执行 3 轮互评 + 修订
8. Agent C 将综合输入翻译为中文（给 D）
9. Agent D 调 DeepSeek 生成中文终稿
10. 发布结构化和可读输出

## 6. HFClient本地行为

实现位置：

- `app/agent_pipeline/hf_client.py`

关键行为：

- 通过 `snapshot_download` 将模型下载到 `/root/models/hf`
- 单进程只保留“当前活跃模型”在显存
- 切模型时会卸载上一模型并清理显存缓存
- `chat_json` 通过“文本生成 + JSON提取 + schema校验”实现

重要影响：

- 首次切换到某模型会触发下载和加载，耗时明显
- A/B/C/D 跨模型切换会带来额外时延

## 7. 提示词映射

提示词文件：

- A: `configs/prompts/agent_a.md`
- B: `configs/prompts/agent_b.md`
- C: `configs/prompts/agent_c.md`
- D: `configs/prompts/agent_d.md`
- 互评：
  - `configs/prompts/critique_a_to_b.md`
  - `configs/prompts/critique_b_to_a.md`
- 修订：
  - `configs/prompts/revise_a.md`
  - `configs/prompts/revise_b.md`

语言策略：

- A/B 提示词为英文分析角色
- C 为翻译角色
- D 为中文深度写作角色（少分点、完整叙述）

## 8. Schema映射

- A 使用：`configs/schemas/hot_analysis.schema.json`
- B 使用：`configs/schemas/novelty_analysis.schema.json`
- 互评使用：`configs/schemas/critique.schema.json`

当前分值口径：

- `hot_score`、`novelty_score` 等均按 0-100 校验

## 9. 产物清单（重点）

单次运行目录：

- `outputs/agent_runs/<run_date>/<run_id>/`

关键文件：

- `ALL_REPORT_xxx.translation_input.json`（翻译前后输入）
- `ALL_REPORT_xxx.a_initial.json`
- `ALL_REPORT_xxx.b_initial.json`
- `ALL_REPORT_xxx.round{1..3}.*.json`
- `final_article_en.txt`
- `final_article_zh.txt`
- `final_translation_artifacts.json`

最终可读主产物：

- `outputs/final_reports/latest_readable.txt`

## 10. 远程主机执行步骤（5090 32G）

### 10.1 安装依赖

```bash
cd /root/xinwenzaocanfenxi
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate py312
python -m pip install -r requirements.txt
```

### 10.2 预下载模型（建议）

```bash
python scripts/download_hf_models.py
```

### 10.3 可选预热

```bash
python scripts/warmup_models.py
```

### 10.4 跑主流程

```bash
python scripts/run_daily_pipeline.py
```

## 11. 常见问题

### 11.1 仍看到 `reports/latest.json`

说明远程机文件未同步到最新版本。重新上传：

- `app/agent_pipeline/loader.py`
- `scripts/verify_structured_data.py`

### 11.2 启动即失败且无模型输出

先检查依赖是否安装齐全：

- `torch`
- `transformers`
- `accelerate`
- `huggingface_hub`

### 11.3 运行慢

原因通常是模型切换频繁（A/B/C/D跨模型）。

可优化：

- 先预下载+预热
- 保持 A/B/D 同模型（当前已这样配置）
- 适度降低 `PIPELINE_WHOLE_REPORT_ITEMS`

## 12. 同步最小文件清单（本次改动）

- `app/common/settings.py`
- `app/agent_pipeline/hf_client.py`
- `app/agent_pipeline/main.py`
- `app/agent_pipeline/agent_b.py`
- `scripts/download_hf_models.py`
- `scripts/warmup_models.py`
- `requirements.txt`
- `app/agent_pipeline/loader.py`
- `scripts/verify_structured_data.py`

以上文件同步后，远程执行 10.1~10.4 即可。