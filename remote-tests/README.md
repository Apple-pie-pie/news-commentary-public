# 远程测试脚本

这个目录用于从本机把仓库上传到远程服务器，并在远程 Linux 机器上执行测试脚本。

当前脚本不再内置任何真实远程目标。执行时请显式传入主机、端口、用户，必要时再覆盖远程基目录。

## 文件说明

- run_remote_smoke.ps1：本机 PowerShell 入口。负责打包、上传、SSH 执行远程测试。
- open_remote_shell.ps1：快速打开远程 SSH shell。
- open_remote_preview.ps1：建立本地 SSH 隧道，通过 localhost 访问远端仅本地绑定的 Web 服务。
- remote_smoke.sh：远程 Linux 上实际执行的测试脚本。

## 远程测试模式

remote_smoke.sh 支持以下模式：

1. help
只检查关键入口脚本是否能正常启动到参数解析层。

2. bootstrap
只安装测试所需依赖，不执行主流程。

3. core
执行核心链路测试：
- step1/scripts/run_local_only.py
- step2/scripts/verify_structured_data.py
- step2/scripts/run_agent_pipeline.py

4. step3
执行图片生成测试：
- 读取 step2/outputs/final_reports/latest_readable.txt
- 复制到 step3/input.txt
- 调用 Node 入口 step3/src/generate.js 生成图片

5. assemble
把最终产物整理到 step/artifacts/latest：
- news_digest.md
- final_analysis_report.md
- images/

6. full
顺序执行 core -> step3 -> assemble。

7. build-frontend
安装 frontend 依赖并构建 frontend/dist。

8. start-web
启动 step1 的 Uvicorn 服务，并由 step1 托管 frontend/dist。

- 默认只绑定远端 `127.0.0.1:8000`
- 不对公网直接暴露

9. stop-web
停止远端正在运行的 step1 Web 服务。

10. status
查看远端 Web 服务状态，并探测首页和 readiness 接口。

11. run-pipeline
执行完整后端批处理链路：core -> step3 -> assemble。

12. web-deploy
执行 Web 部署流程：按需安装依赖、构建 frontend/dist、启动 step1 Web 服务。

13. deploy-full
执行完整演示流程：按需安装依赖、构建前端、启动 Web 服务、运行完整后端批处理链路，并做基本接口校验。

## 本机使用方式

### 只做 help 检查

```powershell
powershell -ExecutionPolicy Bypass -File .\remote-tests\run_remote_smoke.ps1 -Mode help -HostName your.server.example -Port 22 -User deploy -RemoteBaseDir ~/autodl-tmp
```

### 先安装依赖再跑核心链路

```powershell
powershell -ExecutionPolicy Bypass -File .\remote-tests\run_remote_smoke.ps1 -Mode core -HostName your.server.example -Port 22 -User deploy -RemoteBaseDir ~/autodl-tmp -InstallDeps
```

### 远程跑图片生成

```powershell
powershell -ExecutionPolicy Bypass -File .\remote-tests\run_remote_smoke.ps1 -Mode step3 -HostName your.server.example -Port 22 -User deploy -RemoteBaseDir ~/autodl-tmp -InstallDeps
```

### 远程整理最终产物

```powershell
powershell -ExecutionPolicy Bypass -File .\remote-tests\run_remote_smoke.ps1 -Mode assemble -HostName your.server.example -Port 22 -User deploy -RemoteBaseDir ~/autodl-tmp
```

### 远程执行完整链路

```powershell
powershell -ExecutionPolicy Bypass -File .\remote-tests\run_remote_smoke.ps1 -Mode full -HostName your.server.example -Port 22 -User deploy -RemoteBaseDir ~/autodl-tmp -InstallDeps
```

### 远程部署前端 + Web 服务

```powershell
powershell -ExecutionPolicy Bypass -File .\remote-tests\run_remote_smoke.ps1 -Mode web-deploy -HostName your.server.example -Port 22 -User deploy -RemoteBaseDir ~/autodl-tmp -InstallDeps
```

如果你确实需要改绑定地址，可显式覆盖：

```powershell
powershell -ExecutionPolicy Bypass -File .\remote-tests\run_remote_smoke.ps1 -Mode web-deploy -HostName your.server.example -Port 22 -User deploy -RemoteBaseDir ~/autodl-tmp -WebHost 127.0.0.1 -WebPort 8000
```

### 远程部署并跑完整后端链路

```powershell
powershell -ExecutionPolicy Bypass -File .\remote-tests\run_remote_smoke.ps1 -Mode deploy-full -HostName your.server.example -Port 22 -User deploy -RemoteBaseDir ~/autodl-tmp -InstallDeps
```

### 远程查看 Web 服务状态

```powershell
powershell -ExecutionPolicy Bypass -File .\remote-tests\run_remote_smoke.ps1 -Mode status -HostName your.server.example -Port 22 -User deploy -RemoteBaseDir ~/autodl-tmp -SkipUpload
```

### 远程单独重跑后端流水线

```powershell
powershell -ExecutionPolicy Bypass -File .\remote-tests\run_remote_smoke.ps1 -Mode run-pipeline -HostName your.server.example -Port 22 -User deploy -RemoteBaseDir ~/autodl-tmp -SkipUpload
```

### 只上传，不执行

```powershell
powershell -ExecutionPolicy Bypass -File .\remote-tests\run_remote_smoke.ps1 -HostName your.server.example -Port 22 -User deploy -RemoteBaseDir ~/autodl-tmp -SkipRun
```

### 直接连到远程 shell

```powershell
powershell -ExecutionPolicy Bypass -File .\remote-tests\open_remote_shell.ps1 -HostName your.server.example -Port 22 -User deploy
```

### 建立本地预览隧道

```powershell
powershell -ExecutionPolicy Bypass -File .\remote-tests\open_remote_preview.ps1 -HostName your.server.example -Port 22 -User deploy
```

建立隧道后，在本机浏览器打开 `http://127.0.0.1:18000`。

## 远程目录约定

默认上传目录：

- ~/remote-work/news-integration-and-commentary-writing-remote

如果你要换目录，建议显式传入 `-RemoteBaseDir`，并按需用 `-RemoteDir` 覆盖。

## 注意事项

1. 这套脚本默认使用系统里的 ssh、scp、tar。
2. 如果远端首次跑，需要 `-InstallDeps`。
3. core、run-pipeline、deploy-full 模式会真实调用 step1、step2、step3，可能触发网络请求、模型加载和较长执行时间。
4. 远端 Web 服务由 step1 托管 frontend/dist，因此生产构建默认走同源 API，不需要把前端指回 127.0.0.1。
5. 默认绑定是远端 `127.0.0.1:8000`，推荐通过 SSH 隧道在本机访问，而不是暴露公网端口。
6. 远端 step3 走的是 Node 入口 step3/src/generate.js，不依赖 Windows PowerShell。
7. 如果远端没有 node 或 npm，build-frontend、step3、run-pipeline、web-deploy、deploy-full 模式会失败，并提示缺少依赖。
8. 共享脚本、截图或终端输出前，确认主机名、用户名和远程目录没有暴露。