# 新闻早参分析系统 - 交付包详细说明

## 1. 包内容与目标
本交付包用于：
1. 在不依赖原始仓库杂项文件的情况下，快速完成环境搭建与运行。
2. 提供完整代码、配置、脚本、测试与运行文档。
3. 将敏感密钥从代码配置中剥离，仅保留模板并通过本地文件或环境变量注入。

## 2. 目录结构说明
- app/: 核心业务代码
  - agent_pipeline/: 多智能体流程（A/B/C/D/E、路由、辩论、发布、存储、日志）
  - common/: 全局配置与异常定义
- configs/: 运行配置
  - models.yaml: 模型配置（已脱敏，api_key 为空）
  - runtime.yaml: 运行参数
  - prompts/: 各智能体提示词与互评提示词
  - schemas/: 结构化输出 JSON Schema
- docs/: 架构、部署、运维、失败处理、输出规范等文档
- scripts/: 日常执行脚本、全流程脚本、校验脚本、同步脚本
- tests/: 基础单测与冒烟测试
- reports/: 示例输入/输出（latest）
- README.md: 原项目简介
- requirements.txt: Python 依赖
- .env.example: 环境变量模板
- ../step0/secrets.env.example: 本地私密配置模板

## 3. 为什么说这是“有用文件”
本包保留了从“输入 -> 分析 -> 产出 -> 上传/发布”的完整链路所需文件：
1. 核心执行代码（app）
2. 必需配置（configs）
3. 运行与调试脚本（scripts）
4. 验证脚本（tests）
5. 运维文档与规范（docs）
6. 最小样例报告（reports/latest）

已剔除：
1. __pycache__ 缓存
2. 历史产物目录中的大体量中间结果
3. 与运行无直接关系的临时文件

## 4. 安装与运行
### 4.1 环境要求
- Windows / macOS / Linux
- Python 3.10+

### 4.2 创建虚拟环境（可选但推荐）
Windows PowerShell:
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 4.3 安装依赖
```bash
pip install -r requirements.txt
```

### 4.4 配置密钥与环境变量
1. 复制 ../step0/secrets.env.example 为本地 ../step0/secrets.env，并补全必要密钥。
2. 复制 .env.example 为 .env。
3. 将 .env 中对应的敏感项填入本地 ../step0/secrets.env 内同名值，或直接在启动前注入环境变量。
4. 保持 configs/models.yaml 中 api_key 为空，避免密钥散落到代码配置。

建议最少配置：
- DEEPSEEK_API_KEY
- HF_API_KEY
- COS_SECRET_ID
- COS_SECRET_KEY

## 5. 常用执行命令
- 日常总流程：
```bash
python scripts/run_daily_pipeline.py
```

- 单独运行主管线：
```bash
python scripts/run_agent_pipeline.py
```

- 仅 AB：
```bash
python scripts/run_ab_only.py
```

- 全流程并上传：
```bash
python scripts/run_full_with_upload.py
```

- DeepSeek 配置连通性验证：
```bash
python scripts/validate_deepseek_only.py
```

## 6. 输出位置
- 中间与最终运行结果：outputs/agent_runs/
- 最终可读报告：reports/final/latest.md（或脚本生成的 latest 文件）
- 调试信息：outputs/debug/

## 7. 安全与合规建议
1. 本地 ../step0/secrets.env 不要提交到 Git。
2. 仅在本地或受控服务器存放密钥。
3. 定期轮换 DEEPSEEK/COS/HF 密钥。
4. 如果需要共享包给第三方，确认本地 secrets 文件未被打包后再分享。

## 8. 本次整理动作记录
1. 复制了核心代码、配置、文档、脚本、测试与最小示例报告。
2. 清理了 __pycache__。
3. 将 models.yaml 中的 api_key 脱敏为空。
4. 提供了独立密钥模板 ../step0/secrets.env.example。
5. 准备生成 zip 压缩包用于分发。
