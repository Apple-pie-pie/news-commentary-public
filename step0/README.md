# step0 配置中心

step0 采用统一私密配置入口：本地 step0/secrets.env，仓库内只保留 step0/secrets.env.example 模板。

本地 secrets.env 同时服务于 step1、step2、step3、step4、step5，负责集中保存 API Key、邮箱账号、密码、模型路径和少量本地运行参数。仓库已经切到本地交接模式，不再依赖 COS 作为步骤之间的中转层。

## 当前结构

- secrets.env.example：仓库内的安全模板。
- secrets.env：本地私密配置入口，不纳入版本控制。
- shared_config.py：统一解析 step0/secrets.env，并为 Python 脚本提供本地路径和 step1 secrets 映射能力。

## 本地链路约定

1. step1 在本地生成新闻整合排序文档。
2. step2 直接读取 step1/reports/final/latest.md。
3. step3 直接读取 step2 的本地终稿生成图片。
4. step4 直接读取 step/artifacts/latest 下的本地结果发送邮件。

## 统一密钥文件范围

本地 step0/secrets.env 中集中维护以下类型的值：

- DeepSeek 与 Hugging Face 相关密钥。
- SMTP 邮件账号、授权码、收件邮箱。
- step1 的 Graph、Outlook、Tushare、管理后台和模型路径。
- step3 的本地图像生成参数。

## 安全约束

1. step0/secrets.env 已加入根目录 .gitignore。
2. 创建本地配置时，先复制 step0/secrets.env.example，再填写你自己的值。
3. 不要再把真实密钥写回 step1 到 step5 的 README、模板和脚本正文。
4. 如果需要对外分享仓库或打包运行目录，先确认 step0/secrets.env 已删除或未被打包。
5. 如果这些值曾进入 Git 历史，建议立即轮换对应密钥和邮箱授权码。
