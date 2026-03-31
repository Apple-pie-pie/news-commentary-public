# 本地一键总控

这个目录提供新的本地总控入口，用来把 step1 到 step4 串成一条本地链路。

## 主程序

- main.py
- run_local_pipeline.py

## 执行顺序

1. 运行 step1/scripts/run_local_only.py，生成新闻整合排序文档。
2. 运行 step2/scripts/verify_structured_data.py，校验 step1 产物。
3. 运行 step2/scripts/run_agent_pipeline.py，生成最终分析报告。
4. 把 step2 的中文终稿复制到 step3/input.txt。
5. 优先调用 step3/src/generate.js 生成图片；如果本机没有 node，则在 Windows 下回退到 step3/generate.ps1。
6. 整理简化产物到 step/artifacts/latest。
7. 如带 --send-email，则调用 step4/send_report_email.py 发送邮件。

## 最终简化产物

step/artifacts/latest 下只保留三类内容：

- news_digest.md：新闻整合排序后的文档。
- final_analysis_report.md：最终分析报告。
- images/：图片目录。

## 运行方式

```powershell
python step/main.py
```

指定业务日期执行：

```powershell
python step/main.py --date 2026-03-30
```

兼容旧入口：

```powershell
python step/run_local_pipeline.py
```

如果要在最后一步直接发邮件：

```powershell
python step/run_local_pipeline.py --send-email
```

如果要在整理完产物后直接发邮件：

```powershell
python step/run_local_pipeline.py --send-email
```

如果要在总控完成后直接上传 COS：

```powershell
python step/run_local_pipeline.py --upload-cos
```
