# 结构化数据快速验证指南

本文档帮助你快速验证新增的结构化JSON输出功能。

---

## 一、运行分析生成数据

### 1. 本地测试运行

```bash
# Windows PowerShell
$env:PYTHONPATH = "."
python scripts/run_sample_preview.py --window-hours 24 --max-per-source 10000 --skip-cos-upload
```

### 2. 正式每日运行

```bash
# Windows PowerShell
$env:PYTHONPATH = "."
python scripts/run_daily.py
```

---

## 二、验证输出文件

### 1. 检查目录结构

运行完成后，检查 `reports/` 目录：

```powershell
# Windows PowerShell
Get-ChildItem -Path reports -Recurse | Where-Object { $_.Extension -eq ".json" }
```

你应该看到：

```
reports/2026-03-10.json
reports/latest.json
reports/articles/2026-03-10/article_123.json
reports/articles/2026-03-10/article_124.json
...
```

### 2. 快速查看日报 JSON

```powershell
# 查看最新日报概览
Get-Content reports/latest.json -Encoding UTF8 | ConvertFrom-Json | ConvertTo-Json -Depth 3
```

### 3. 查看单篇文章 Dossier

```powershell
# 找到第一个 dossier 文件
$firstDossier = Get-ChildItem "reports/articles/*/article_*.json" | Select-Object -First 1
Get-Content $firstDossier.FullName -Encoding UTF8 | ConvertFrom-Json | ConvertTo-Json -Depth 3
```

---

## 三、Python 快速验证脚本

创建 `scripts/verify_structured_data.py`：

```python
"""验证结构化数据输出"""
import json
from pathlib import Path
from datetime import datetime, timedelta

def verify_latest_report():
    """验证最新日报"""
    print("\n=== 验证日报 JSON ===")
    
    report_path = Path("reports/latest.json")
    if not report_path.exists():
        print("❌ 未找到 latest.json")
        return False
    
    with report_path.open("r", encoding="utf-8") as f:
        report = json.load(f)
    
    print(f"✓ Run ID: {report['run_id']}")
    print(f"✓ 生成时间: {report['generated_at']}")
    print(f"✓ 总文章数: {report['statistics']['total_articles']}")
    print(f"✓ 聚类数: {report['statistics']['clusters_count']}")
    print(f"✓ 数据源: {', '.join(report['statistics']['sources'])}")
    print(f"✓ Top 文章: {len(report.get('top_articles', []))} 篇")
    
    return True

def verify_article_dossiers():
    """验证文章 dossiers"""
    print("\n=== 验证文章 Dossiers ===")
    
    articles_dir = Path("reports/articles")
    if not articles_dir.exists():
        print("❌ 未找到 articles 目录")
        return False
    
    # 查找最近的日期目录
    date_dirs = sorted([d for d in articles_dir.iterdir() if d.is_dir()], reverse=True)
    if not date_dirs:
        print("❌ articles 目录为空")
        return False
    
    latest_date_dir = date_dirs[0]
    dossier_files = list(latest_date_dir.glob("article_*.json"))
    
    print(f"✓ 最新日期: {latest_date_dir.name}")
    print(f"✓ Dossier 文件数: {len(dossier_files)}")
    
    if not dossier_files:
        print("❌ 未找到任何 dossier 文件")
        return False
    
    # 验证第一个 dossier 的完整性
    with dossier_files[0].open("r", encoding="utf-8") as f:
        dossier = json.load(f)
    
    required_fields = [
        "article_id", "date", "title", "summary", "full_text",
        "source", "category", "tags", "related_articles", "url", "publish_time"
    ]
    
    missing_fields = [field for field in required_fields if field not in dossier]
    if missing_fields:
        print(f"❌ 缺失字段: {missing_fields}")
        return False
    
    print(f"✓ 示例 Dossier (article_id={dossier['article_id']}):")
    print(f"  - 标题: {dossier['title'][:50]}...")
    print(f"  - 来源: {dossier['source']}")
    print(f"  - 分类: {dossier['category']}")
    print(f"  - 重要性: {dossier['importance_score']}")
    print(f"  - 相关文章: {len(dossier['related_articles'])} 篇")
    print(f"  - 标签: {', '.join(dossier['tags'][:5])}")
    
    return True

def list_top_articles():
    """列出 Top 10 重要文章"""
    print("\n=== Top 10 重要文章 ===")
    
    # 读取日报
    report_path = Path("reports/latest.json")
    if not report_path.exists():
        print("❌ 未找到 latest.json")
        return
    
    with report_path.open("r", encoding="utf-8") as f:
        report = json.load(f)
    
    # 找到最新日期目录
    articles_dir = Path("reports/articles")
    date_dirs = sorted([d for d in articles_dir.iterdir() if d.is_dir()], reverse=True)
    if not date_dirs:
        return
    
    latest_date_dir = date_dirs[0]
    
    # 读取所有 dossiers
    all_dossiers = []
    for dossier_file in latest_date_dir.glob("article_*.json"):
        with dossier_file.open("r", encoding="utf-8") as f:
            all_dossiers.append(json.load(f))
    
    # 按重要性排序
    all_dossiers.sort(key=lambda x: x.get('importance_score', 0), reverse=True)
    
    # 打印 Top 10
    for i, d in enumerate(all_dossiers[:10], 1):
        score = d.get('importance_score', 0)
        title = d.get('title', '')[:60]
        source = d.get('source', '')
        print(f"{i:2}. [{score:5.1f}] {title}... ({source})")

def main():
    print("=" * 70)
    print("结构化数据验证工具")
    print("=" * 70)
    
    success = True
    
    # 验证日报 JSON
    if not verify_latest_report():
        success = False
    
    # 验证文章 dossiers
    if not verify_article_dossiers():
        success = False
    
    # 列出 Top 文章
    list_top_articles()
    
    print("\n" + "=" * 70)
    if success:
        print("✓ 所有验证通过！结构化数据正常生成。")
    else:
        print("❌ 验证失败，请检查上述错误信息。")
    print("=" * 70)

if __name__ == "__main__":
    main()
```

### 运行验证脚本

```bash
python scripts/verify_structured_data.py
```

---

## 四、常见问题排查

### 问题 1: 未生成 JSON 文件

**可能原因**：
- 旧代码未更新
- 运行过程出错中断

**解决方案**：
```bash
# 确保代码最新
git pull

# 重新运行分析
python scripts/run_sample_preview.py --window-hours 24
```

### 问题 2: Dossier 缺少字段

**可能原因**：
- 某些流水线阶段被禁用（如 summary, clustering）

**解决方案**：
- 检查 `config/settings.yaml` 中的 pipeline 配置
- 缺失的字段会有默认值（如 summary 为空字符串）

### 问题 3: related_articles 为空

**可能原因**：
- 聚类被禁用
- 该文章未被分配到任何簇
- 该文章是簇中唯一成员

**解决方案**：
- 正常现象，不是错误
- 确保 `cluster_enabled: true` 在 settings.yaml 中

---

## 五、与 Agent 工作流集成

### 准备基线输入

```python
"""为 Agent 准备输入"""
import json
from pathlib import Path

def load_article_for_agent(article_id: int, date_key: str) -> dict:
    """加载文章及其上下文"""
    dossier_path = Path(f"reports/articles/{date_key}/article_{article_id}.json")
    
    with dossier_path.open("r", encoding="utf-8") as f:
        dossier = json.load(f)
    
    # 构建 Agent 输入格式
    return {
        "article": {
            "id": dossier["article_id"],
            "title": dossier["title"],
            "summary": dossier["summary"],
            "content": dossier["full_text"],
            "source": dossier["source"],
            "date": dossier["date"],
        },
        "metadata": {
            "importance": dossier["importance_score"],
            "sentiment": dossier["sentiment_score"],
            "is_representative": dossier["is_representative"],
            "cluster_size": len(dossier["related_articles"]) + 1,
        },
        "context": {
            "related_titles": [
                r["title"] for r in dossier["related_articles"]
            ],
            "tags": dossier["tags"],
        }
    }

# 使用示例
agent_input = load_article_for_agent(article_id=123, date_key="2026-03-10")
print(json.dumps(agent_input, ensure_ascii=False, indent=2))
```

---

## 六、定期清理策略

### 清理临时 Dossiers（可选）

```python
"""清理过期的 temporary 模式文章"""
from pathlib import Path
from datetime import datetime, timedelta
import json

def cleanup_temporary_dossiers(days_to_keep: int = 7):
    """清理超过保留期的 temporary 文章"""
    articles_dir = Path("reports/articles")
    cutoff_date = datetime.now() - timedelta(days=days_to_keep)
    
    removed_count = 0
    for date_dir in articles_dir.iterdir():
        if not date_dir.is_dir():
            continue
        
        for dossier_file in date_dir.glob("article_*.json"):
            with dossier_file.open("r", encoding="utf-8") as f:
                dossier = json.load(f)
            
            # 只删除 temporary 模式且非代表性的文章
            if (dossier.get("storage_mode") == "temporary" 
                and not dossier.get("is_representative")):
                dossier_file.unlink()
                removed_count += 1
    
    print(f"清理了 {removed_count} 个临时 dossier 文件")

# 执行清理（保留最近7天的temporary文章）
cleanup_temporary_dossiers(days_to_keep=7)
```

---

## 七、下一步行动

1. ✅ **运行一次完整分析**，生成结构化数据
2. ✅ **运行验证脚本**，确认数据完整性
3. ✅ **检查 DATA_STRUCTURE.md**，理解字段含义
4. 🔲 **设计 Agent 工作流**（参考用户提供的资料）
5. 🔲 **建立 Baseline Agent**，测试单篇分析
6. 🔲 **收集评测数据**，准备 eval 集

---

**提示**: 结构化数据已经准备好，但请**不要急于训练模型**。先完成 Baseline Agent 和 Eval 框架，再考虑 fine-tuning。
