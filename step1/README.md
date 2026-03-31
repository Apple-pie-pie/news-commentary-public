# 新闻早餐系统（上线执行版）

本仓库是按你的最终方案搭建的“先框架、后实连”实现。
当前默认模式是 `dry_run_only=true`，即只跑本地演示流程，不实际访问外部网站、邮箱、云服务。

本 README 是总手册，包含：
1. 当前程序体检结论
2. 缺失项清单
3. 如何落地到腾讯云
4. 你需要再做什么
5. 历史遗留/未使用内容

## 0. 一页式上线清单

按顺序完成以下 8 项，即可从本地演练切到线上运行。

1. 安装依赖：`pip install -r requirements.txt`
2. 安装浏览器：`playwright install chromium`
3. 填写 `config/secrets.yaml`（腾讯云、SMTP、Graph、模型路径）
4. 填写 `config/sources.yaml`（seeds、Substack publications、paid_links）
5. 放置 Substack cookie：`data/cookies/substack_cookies.json`
6. 启动服务后检查：`GET /admin/readiness`
7. 切换 live：`config/settings.yaml` 中 `runtime.dry_run_only: false`
8. 触发首轮任务：`POST /admin/run-now`

建议标准：`/admin/readiness` 的 `all_ready_for_live=true` 后再切换 `dry_run_only=false`。

首次使用时，建议先一次性完成第 1 和第 2 项，再继续填写配置和调试，避免运行到网页抓取或付费页提取时才发现依赖没有装全。

另外，step1 使用的是你本机或算力机上已经就绪的本地模型路径，不会在主流程里自动帮你下载模型。首次使用前，需要先把模型文件准备好，并确保配置里的模型路径可读可用，再进入 live 调试。

## 当前运行配置（2026-03-09）

按当前业务约束，系统已切为以下行为：

1. 部署区域：默认按中国大陆网络环境运行。
2. 运行方式：当前阶段手动触发，首页提供“开始收集”按钮。
3. 定时策略：`scheduler.enabled=false`，后台代码保留后续开启定时能力。
4. 报告接收邮箱：以部署环境的私密配置为准，统一在 step0 中维护来源。
5. 国内网页源：仅 `CCTV` 与 `Xinhua`。
6. 国外网页源：仅 `Guardian`（单一来源）。
7. Substack 跟踪：`peterdiamandis`（已保留付费订阅标记）。
8. Outlook 账号：以私密配置为准，建议从 step0 同步到部署环境使用。
9. 报告首页：每条新闻第一行显示情感分。
10. 国际新闻详情页：中文正文在前，原文在后。
11. 原始数据保留策略：继续执行既有 `raw_retention_days` 机制。
12. 旧报告点击逻辑：若正文已不可用，则直接跳转原始来源链接。

## 1. 当前体检结论

### 1.1 已完成（可运行）
1. 后端入口与路由框架
2. 按自然日窗口（00:00-24:00）编排日报流水线
3. 三桶分流（`CN_WEB`、`INTL_WEB`、`MAIL_SUBS`）
4. SQLite 数据表结构（与方案字段基本对齐）
5. 报告渲染与落盘（`reports/latest.html`）
6. 本地调度器（APScheduler）
7. 后台基础 API（设置、数据源、日志、邮箱管理）
8. 备份脚本与部署文档骨架
9. 网页新闻真实抓取能力（CCTV/新华/Guardian）
10. Outlook Graph 实连读取（含 delta link 本地持久化）
11. Substack RSS 抓取，支持可选 Playwright 付费页提取
12. COS 上传能力（凭据就绪时直传，缺失时自动本地回退）
13. SMTP 发信能力（凭据就绪时真实发送，缺失时本地回退）

### 1.2 当前默认行为
1. `config/settings.yaml` 中 `runtime.dry_run_only: true`
2. 抓取阶段使用本地演示数据 `app/services/demo_data_service.py`
3. 不调用真实 CCTV/新华/Guardian/Outlook/Substack
4. 不调用真实 COS/SES

### 1.3 关键文件位置
1. 程序入口：`app/main.py`
2. 主流水线：`app/services/pipeline_service.py`
3. 抓取调度：`app/services/fetch_service.py`
4. 数据库模型：`app/storage/schemas.py`
5. 报告 API：`app/api/report_api.py`
6. 后台 API：`app/api/admin_api.py`
7. 邮箱管理 API：`app/api/mail_api.py`
8. 配置文件：`config/settings.yaml`、`config/secrets.yaml`、`config/sources.yaml`

## 2. 差什么（未完成项）

以下是从“框架版”到“生产版”必须补齐的内容。

### 2.1 数据接入真实化
1. 已实现基础实连，但还需你提供正式凭据和源列表完成生产验证
2. Outlook 当前 delta 状态保存在本地文件，未写入 `sync_state` 表
3. Substack 付费页抓取依赖 cookie 有效性与页面结构稳定性

### 2.2 模型能力真实化
1. 现已支持“模型可用则真实推理，不可用则自动降级”的双模式
2. 生产建议：将本地模型路径写入 `config/secrets.yaml` 的 `models` 字段
3. 若未配置模型，系统仍可运行，但评分质量会低于生产目标

### 2.3 业务逻辑仍为简化版
1. 聚类已实现“一级去重 + embedding 相似度 + reranker 灰区复核”的基础版，仍需线上调参与效果评估
2. 代表文选择还未按你定义的多维评分
3. 重要性筛选逻辑存在，但模型打分仍占位
4. 国际新闻“代表文全文翻译”未落地
5. 原始数据上传 COS、生命周期联动未落地
6. SES API 直连未写，当前使用 SMTP 路径


### 2.4 安全与工程化待补
1. `/admin/login` 只是明文配置比对，未做 token/session
2. `POST /admin/settings`、`POST /admin/sources` 未做权限与字段校验
3. 未接入 Alembic 迁移流程
4. 无自动化测试（单元/集成）

## 3. 如何落地（从现在到上线）

### 阶段 A：保持离线演练
1. 安装依赖并启动服务
2. 调用 `POST /admin/run-now`，默认生成上一完整自然日的日报；如需补跑指定日期，可传 `?date=YYYY-MM-DD`
3. 检查 `reports/latest.html` 和 `data/db/news_hub.db`
4. 确认流程、字段、页面结构符合你的预期

### 阶段 B：逐步切实连（建议顺序）
1. 先接网页抓取（CCTV/新华/Guardian）
2. 再接 Outlook Graph（含 delta token）
3. 再接 Substack（RSS + cookie + Playwright）
4. 再接模型本地推理（Qwen/BGE/Reranker/Sentiment）
5. 再接 COS 上传和 7 天生命周期策略联动
6. 最后接 SES 发信与多收件人后台管理

### 阶段 C：上线收尾
1. 切换 `runtime.dry_run_only` 为 `false`
2. 配置 Nginx + HTTPS
3. 配置 systemd 或 supervisor 常驻
4. 验证日任务、备份、恢复、日志告警

## 4. 你还需要做什么

你要提供的人工输入如下。

### 4.1 云与域名
1. 腾讯云 `SecretId` / `SecretKey`
2. COS bucket 名和 region
3. SES 发件域、发件邮箱、SMTP/API 凭据
4. 站点域名与 HTTPS 证书

### 4.2 Outlook / Graph
1. `client_id`
2. `tenant_id`
3. 首次授权登录完成

### 4.3 Substack
1. publication 列表
2. 登录态 cookie 文件（放到 `data/cookies/substack_cookies.json`）

### 4.4 报告与运维偏好
1. 收件邮箱清单（可多个）
2. 邮件主题格式
3. 是否启用失败告警邮件

## 5. 历史遗留与未使用内容

这是当前仓库里可以确认的遗留/未使用项。

1. `src/` 目录目前为空，属于历史残留结构，可保留也可删除。
2. `app/static/report.css` 当前未被模板引用。
3. `app/templates/cluster_detail.html`、`app/templates/article_detail.html`、`app/templates/email_daily.html` 暂未在代码中使用。
4. `scripts/init_schema.sql` 与 SQLAlchemy `Base.metadata.create_all()` 存在功能重叠，当前主路径不依赖该 SQL。
5. `app/storage/db.py` 的 `get_db_session()` 当前未被路由依赖注入使用。
6. `app/services/types.py` 的 `PipelineWindow` 未被使用。

这些遗留不影响当前运行，但建议在进入生产阶段前做一次清理，避免后续维护混淆。

## 6. 本地启动与验证

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

触发一次离线全流程：

```bash
curl -X POST http://127.0.0.1:8000/admin/run-now

# 补跑某一天
curl -X POST "http://127.0.0.1:8000/admin/run-now?date=2026-03-30"
```

验证点：
1. `GET /report/latest` 可访问
2. `GET /report/meta/latest` 有 run_id
3. `data/db/news_hub.db` 已写入 `documents`、`report_runs`、`report_items`

上线前自检：

```bash
curl http://127.0.0.1:8000/admin/readiness
```

若返回 `all_ready_for_live=false`，按返回的 `checks` 补齐配置再切 live。

## 7. 切换到真实模式

修改 `config/settings.yaml`：

```yaml
runtime:
  dry_run_only: false
```

注意：切到真实模式前，必须先完成第 4 节所有人工输入，并补齐第 2 节未完成项代码。

切换后建议执行：

```bash
curl -X POST http://127.0.0.1:8000/admin/run-now
curl http://127.0.0.1:8000/report/meta/latest
```

预期：`mode=live` 且 `fetched > 0`（在数据源可访问时）。

## 8. 路由索引

1. `GET /`
2. `POST /admin/run-now`
3. `POST /admin/login`
4. `GET /admin/settings`
5. `POST /admin/settings`
6. `GET /admin/sources`
7. `POST /admin/sources`
8. `GET /admin/jobs`
9. `GET /admin/logs`
10. `GET /admin/readiness`
11. `GET /mail/targets`
12. `POST /mail/targets`
13. `PUT /mail/targets/{id}`
14. `DELETE /mail/targets/{id}`
15. `GET /report/latest`
16. `GET /report/{yyyy-mm-dd}`
17. `GET /report/cluster/{cluster_id}`
18. `GET /report/article/{document_id}`

## 9. 当前结论（给你的一句话）

这个仓库已经具备“可上线代码能力”，默认是安全离线模式；你补齐凭据并通过 `/admin/readiness` 后即可切到 live 运行。