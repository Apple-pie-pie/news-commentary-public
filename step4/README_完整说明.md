# 自动新闻报告邮件发送器（完整说明）

## 1. 项目用途
本项目用于自动发送新闻报告邮件，当前默认读取本地整理目录。

程序会：
- 读取 `txt` 正文内容
- 收集图片及附加文件
- 通过 SMTP SSL 发送邮件

---

## 2. 文件结构与职责
- `send_report_email.py`：主程序，负责读取内容、构建邮件、发送邮件。
- `email_config.py`：公开配置（非敏感），包括本地来源目录、邮件主题等。
- `../step0/secrets.env.example`：本地私密配置模板。
- `README_完整说明.md`：本说明文档。

---

## 3. 运行环境
- 操作系统：Windows（其他系统也可运行）
- Python：建议 3.10+

安装依赖：当前本地 SMTP 模式仅依赖 Python 标准库，无需额外第三方包。

首次使用建议：在开始配置邮箱前，先确认这一点即可。step4 当前不需要执行 `pip install`，`requirements.txt` 仅作为占位说明保留。

---

## 4. 配置说明

### 4.1 敏感配置（仅在本地 `../step0/secrets.env`）
请先复制 `../step0/secrets.env.example` 为本地 `../step0/secrets.env`，再仅在该文件内维护以下字段：
- `SMTP_USER`
- `SMTP_PASSWORD`
- `FROM_EMAIL`
- `TO_EMAIL`

安全要求：
- 不要把以上值写入其他文件。
- 不要把该文件上传到公开仓库。

### 4.2 非敏感配置（`email_config.py`）
可按需求调整：
- SMTP 公共参数：`SMTP_HOST`、`SMTP_PORT`
- 读取来源：`SOURCE_TYPE`（当前固定为 `local`）
- 本地模式参数：`TARGET_DIR`、`TARGET_TXT_NAME`
- 附件扩展设置：`EXTRA_ATTACH_NAMES`、`IMAGE_EXTS`
- 邮件主题前缀：`SUBJECT_PREFIX`

---

## 5. 运行模式

### 5.1 本地模式（local）
1. 设置 `SOURCE_TYPE = "local"`
2. 默认 `TARGET_DIR` 已指向 `../step/artifacts/latest`
3. 程序会读取 `final_analysis_report.md` 作为邮件正文来源
4. 程序会自动把 `images/` 目录中的图片作为附件
5. `news_digest.md` 会作为额外附件附加到邮件

---

## 6. 运行方法
在项目目录执行：

```powershell
python send_report_email.py
```

成功时终端会输出：
- `Email sent successfully.`
- `Source mode: ...`
- `Images attached: ...`

---

## 7. 常见问题排查

### 7.1 SMTP 登录失败
可能原因：
- `SMTP_PASSWORD` 不是授权码
- SMTP 服务未开启
- 端口或主机设置错误

处理建议：
- 确认邮箱后台 SMTP 开关已开启
- 使用授权码而非网页登录密码
- 核对 `SMTP_HOST` 与 `SMTP_PORT`

### 7.2 本地模式找不到文件
可能原因：
- `TARGET_DIR` 路径错误
- `TARGET_TXT_NAME` 文件名不匹配

处理建议：
- 检查目录是否存在
- 检查文件名大小写与后缀

### 7.3 附件数量与预期不一致
可能原因：
- 文件扩展名不在 `IMAGE_EXTS`
- `EXTRA_ATTACH_NAMES` 指向了不存在文件

处理建议：
- 扩充 `IMAGE_EXTS`
- 检查 `EXTRA_ATTACH_NAMES` 的路径/文件名

---

## 8. 安全与发布建议
- 建议将 `step0/secrets.env` 纳入忽略列表。
- 不要在聊天记录、截图、日志中暴露密钥值。
- 定期轮换 SMTP 授权码与 COS 密钥。

---

## 9. 推荐打包内容
建议把以下文件作为可运行最小集合：
- `send_report_email.py`
- `email_config.py`
- `../step0/secrets.env.example`
- `README_完整说明.md`

可选：
- `requirements.txt`

---

## 10. 快速检查清单
- [ ] 已设置 `SOURCE_TYPE`
- [ ] 本地或 COS 参数已正确填写
- [ ] 本地 `../step0/secrets.env` 中密钥已更新
- [ ] 已在测试邮箱验证发送成功

完成以上步骤后即可稳定使用。
