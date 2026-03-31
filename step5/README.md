# step5 腾讯云 COS 上传

这个目录负责把总控产物上传到腾讯云 COS。

默认上传源目录是：

- step/artifacts/latest/news_digest.md
- step/artifacts/latest/final_analysis_report.md
- step/artifacts/latest/images/

## 首次使用先安装依赖

第一次使用 step5 时，先安装本步骤依赖，再配置 COS 并执行上传。

如果你在仓库根目录：

```powershell
pip install -r step5/requirements.txt
```

如果你已经在 `step5` 目录：

```powershell
pip install -r requirements.txt
```

## 文件说明

- upload_to_cos.py：上传主程序。
- requirements.txt：本目录最小依赖。
- outputs/latest_upload.json：最近一次上传的本地清单。

## 配置

先复制 step0/secrets.env.example 为本地 step0/secrets.env，再补这几个变量：

```env
COS_SECRET_ID=你的 SecretId
COS_SECRET_KEY=你的 SecretKey
COS_REGION=ap-guangzhou
COS_BUCKET=你的专用桶名-APPID
COS_ARTIFACT_PREFIX=news-integration-and-commentary
```

说明：

1. COS_BUCKET 必须填完整桶名，格式通常是 桶名-APPID。
2. COS_ARTIFACT_PREFIX 是桶内目录前缀，可以理解为这个项目自己的根目录。
3. upload_to_cos.py 会优先读取 COS_BUCKET；如果没填，会回退读 COS_OUTPUT_BUCKET。

## 单独执行

```powershell
python step5/upload_to_cos.py
```

指定本地目录和远端前缀：

```powershell
python step5/upload_to_cos.py --source-dir step/artifacts/latest --remote-prefix news-prod/daily
```

## 通过总控执行

```powershell
python step/run_local_pipeline.py --upload-cos
```

如需补跑某个业务日期并在最后上传：

```powershell
python step/run_local_pipeline.py --date 2026-03-30 --upload-cos
```

## 如何创建项目专用 COS 桶

1. 登录腾讯云控制台，进入对象存储 COS。
2. 选择创建存储桶。
3. 地域建议和你的算力、服务器同地域，比如广州就用 ap-guangzhou。
4. 桶名称建议单独给这个项目，例如 news-integration-prod，控制台会自动生成完整名 news-integration-prod-APPID。
5. 访问权限建议先用私有读写，后续如果要外链再单独配访问策略或 CDN。
6. 创建完成后，到 API 密钥管理里拿到 SecretId 和 SecretKey，写入本地 step0/secrets.env。
7. 把完整桶名写到 COS_BUCKET，把项目目录写到 COS_ARTIFACT_PREFIX，例如 news-integration-and-commentary/prod。

## 建议的桶内目录结构

```text
news-integration-and-commentary/
  latest/
    news_digest.md
    final_analysis_report.md
    images/
      *.png
```