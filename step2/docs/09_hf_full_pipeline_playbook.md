# HF全链路运行手册（输入、模型、流程、产物）

## 1. 文档目标

本手册说明当前项目在 Hugging Face 路线下的完整执行链路，覆盖以下内容：

- 输入从哪里来，按什么优先级读取
- 模型如何分工与调用
- A、B、D 生成与 C 翻译的顺序
- 每一步会生成哪些文件
- 如何从本地推送到远程并一键运行
- 常见错误与处理方式

适用代码版本以以下文件为准：

- [app/agent_pipeline/main.py](app/agent_pipeline/main.py)
- [app/agent_pipeline/hf_client.py](app/agent_pipeline/hf_client.py)
- [app/agent_pipeline/agent_b.py](app/agent_pipeline/agent_b.py)
- [configs/models.yaml](configs/models.yaml)
- [scripts/run_daily_pipeline.py](scripts/run_daily_pipeline.py)

## 2. 当前模型分工（HF路线）

模型配置在 [configs/models.yaml](configs/models.yaml)。

- Agent A: meta-llama/Llama-3.2-1B
- Agent B: Jackrong/Qwen3.5-27B-Claude-4.6-Opus-Reasoning-Distilled
- Agent C: tencent/HY-MT1.5-1.8B
- Agent D: bigscience/bloom

职责分工：

- Agent C（第一次）把中文输入翻译成英文，供 A/B 使用
- Agent A、B 用英文提示词做结构化分析并多轮互评修订
- Agent D 基于 A/B 最终结果写英文终稿
- Agent C（第二次）把英文终稿翻译回中文

最终最重要产物是中文终稿。

## 3. 前置条件

### 3.1 Hugging Face 访问权限

你需要在 Hugging Face 账号中确认模型访问权限，尤其是 gated 模型（例如 Llama 系列）。

### 3.2 HF API Key

运行机上必须有可用 token，建议使用环境变量：

- HF_API_BASE=https://router.huggingface.co/v1
- HF_API_KEY=你的token

相关模板见 [.env.example](.env.example)。

### 3.3 腾讯云 COS

输入和输出走 COS，需要可用密钥与权限（List/Get/Put）。

## 4. 输入来源与选择逻辑

主流程读取由 [app/agent_pipeline/loader.py](app/agent_pipeline/loader.py) 控制，优先级是：

1. reports/final/latest.md
2. reports/final/document-*.md 或 reports/final/YYYY-MM-DD.md
3. reports/latest.json
4. reports/YYYY/MM/DD/latest.json

说明：

- 若是 Markdown，会尽量解析全文文章块，优先使用更完整的正文数据
- 最终会得到 NewsRecord 列表进入标准化

校验脚本 [scripts/verify_structured_data.py](scripts/verify_structured_data.py) 是单独的结构检查，主要保证字段齐全。

## 5. 总流程（run_daily_pipeline）

入口脚本是 [scripts/run_daily_pipeline.py](scripts/run_daily_pipeline.py)。

总共 5 步：

1. 同步输入: scripts/sync_from_cos.py
2. 校验输入: scripts/verify_structured_data.py
3. 模型预热: scripts/warmup_models.py
4. 主流程分析: scripts/run_agent_pipeline.py
5. 上传输出: scripts/sync_to_cos.py

已做进度输出，终端会显示 1/5 到 5/5。

## 6. 主流程详细步骤（run_agent_pipeline -> run_pipeline）

主逻辑在 [app/agent_pipeline/main.py](app/agent_pipeline/main.py)。

### 6.1 加载与路由

- 读取输入并标准化
- 路由后得到 deep-analysis items
- 当前整份模式会截取前 100 条作为联合分析输入
- 构造一个汇总分析项，ID 形如 ALL_REPORT_YYYYMMDD

### 6.2 输入翻译（中文 -> 英文）

- 使用 Agent C 模型进行翻译
- 保存文件：
  - outputs/agent_runs/<run_date>/<run_id>/ALL_REPORT_xxx.translation_input.json
- 内容包含 source_text 和 translated_text

### 6.3 A、B 初稿

- Agent A 用英文提示词产出 hot_analysis.schema.json 对应结构
- Agent B 用英文提示词产出 novelty_analysis.schema.json 对应结构
- 保存：
  - ALL_REPORT_xxx.a_initial.json
  - ALL_REPORT_xxx.b_initial.json

### 6.4 三轮互评与修订

每轮执行：

- A 评 B
- B 评 A
- A 基于评审修订
- B 基于评审修订

保存每轮四个文件，例如 round1：

- ALL_REPORT_xxx.round1.a_critique_b.json
- ALL_REPORT_xxx.round1.b_critique_a.json
- ALL_REPORT_xxx.round1.a_revision.json
- ALL_REPORT_xxx.round1.b_revision.json

共 3 轮。

### 6.5 D 英文成文

- Agent D 读取 A/B 最终结果，生成英文终稿
- 保存：
  - outputs/agent_runs/<run_date>/<run_id>/final_article_en.txt

### 6.6 C 回译中文

- Agent C 把英文终稿翻译为中文
- 保存：
  - outputs/agent_runs/<run_date>/<run_id>/final_article_zh.txt

### 6.7 翻译前后合并产物

- 保存：
  - outputs/agent_runs/<run_date>/<run_id>/final_translation_artifacts.json
- 包含：
  - final_article_en
  - final_article_zh

### 6.8 发布与结构化输出

由 [app/agent_pipeline/publisher.py](app/agent_pipeline/publisher.py) 发布：

- outputs/final_reports/latest.md
- outputs/final_reports/latest_readable.txt
- outputs/final_reports/latest.html
- 按 run_id、时间戳、日期的快照

同时写入结构化索引：

- outputs/structured/latest.json
- outputs/structured/YYYY/MM/DD/latest.json
- outputs/structured/YYYY/MM/DD/result-<run_id>.json

## 7. 各步骤生成内容一览

在单次运行目录 outputs/agent_runs/<run_date>/<run_id> 下，关键文件包括：

- ALL_REPORT_xxx.translation_input.json
- ALL_REPORT_xxx.a_initial.json
- ALL_REPORT_xxx.b_initial.json
- ALL_REPORT_xxx.round1.*.json
- ALL_REPORT_xxx.round2.*.json
- ALL_REPORT_xxx.round3.*.json
- final_article_en.txt
- final_article_zh.txt
- final_translation_artifacts.json
- run_meta.json
- per_item_results.json

你要求的翻译前后文章已覆盖：

- 翻译前英文终稿: final_article_en.txt
- 翻译后中文终稿: final_article_zh.txt

## 8. 远程运行（最简）

远程机命令（按顺序）：

1. cd /root/xinwenzaocanfenxi
2. source /usr/local/miniconda3/etc/profile.d/conda.sh
3. conda activate py312
4. export PYTHONPATH=/root/xinwenzaocanfenxi
5. export HF_API_BASE=https://router.huggingface.co/v1
6. export HF_API_KEY=你的token
7. python scripts/run_daily_pipeline.py

## 9. 本地推送到远程（不走 git）

建议只传变更文件，示例：

- app/agent_pipeline/main.py
- app/agent_pipeline/hf_client.py
- app/agent_pipeline/agent_b.py
- app/agent_pipeline/agent_d.py
- configs/models.yaml
- configs/prompts/agent_a.md
- configs/prompts/agent_b.md
- configs/prompts/agent_d.md
- scripts/warmup_models.py

## 10. 常见问题与处理

### 10.1 404 或 model not found

原因：模型 ID 无效或无权限。

处理：

- 检查 configs/models.yaml 与环境变量 MODEL_AGENT_*
- 检查 HF_API_KEY 是否有该模型访问权限

### 10.2 JSON 解析失败（Expecting value）

原因：模型返回空文本或非 JSON。

处理：

- 降低 temperature
- 缩短输入（当前已限制到前 100 条）
- 检查提示词是否明确要求 strict JSON

### 10.3 字段校验失败（分数越界）

原因：模型输出尺度与 schema 不一致。

处理：

- 调整 schema 范围或提示词尺度说明
- 当前 hot 与 novelty 分数已按 0-100 口径

### 10.4 终端输出太长影响阅读

已做优化：

- sync_from_cos / sync_to_cos 默认只输出摘要和 preview
- 如需全量明细才开启 verbose

## 11. 验收标准

一轮运行完成后，至少检查：

- final_article_en.txt 存在
- final_article_zh.txt 存在
- final_translation_artifacts.json 存在
- outputs/final_reports/latest_readable.txt 为中文终稿
- outputs/structured/latest.json 中 final_report.body_markdown 为中文

以上满足后，可认为翻译链路与成文链路均已闭环。