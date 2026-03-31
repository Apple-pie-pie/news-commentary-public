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
    print(f"✓ 全量文章数: {report['statistics'].get('total_articles_all', report['statistics']['total_articles'])}")
    print(f"✓ 聚类数: {report['statistics']['clusters_count']}")
    print(f"✓ 数据源: {', '.join(report['statistics']['sources'])}")
    print(f"✓ Top 文章: {len(report.get('top_articles', []))} 篇")

    feed = report.get("agent_feed", [])
    if len(feed) > 100:
        print(f"❌ agent_feed 超过100条: {len(feed)}")
        return False
    print(f"✓ Agent Feed: {len(feed)} 条（上限100）")

    if feed:
        required_feed_fields = [
            "article_id",
            "title",
            "summary",
            "full_text",
            "source",
            "category",
            "dossier_path",
        ]
        missing = [k for k in required_feed_fields if k not in feed[0]]
        if missing:
            print(f"❌ agent_feed 字段缺失: {missing}")
            return False
        print("✓ Agent Feed 字段完整（支持点读+dossier+全文兜底）")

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
        "article_id",
        "date",
        "title",
        "summary",
        "full_text",
        "source",
        "category",
        "tags",
        "related_articles",
        "url",
        "publish_time",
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
    all_dossiers.sort(key=lambda x: x.get("importance_score", 0), reverse=True)

    # 打印 Top 10
    for i, d in enumerate(all_dossiers[:10], 1):
        score = d.get("importance_score", 0)
        title = d.get("title", "")[:60]
        source = d.get("source", "")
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
