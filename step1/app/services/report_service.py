from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from textwrap import shorten


class ReportService:
    def __init__(self) -> None:
        pass

    @staticmethod
    def _representative_items(items: list[dict]) -> list[dict]:
        by_cluster: dict[str, list[dict]] = {}
        singletons: list[dict] = []

        for item in items:
            cid = str(item.get("cluster_id", "") or "")
            if not cid:
                singletons.append(item)
                continue
            by_cluster.setdefault(cid, []).append(item)

        reps: list[dict] = []
        for cid, members in by_cluster.items():
            rep = next((x for x in members if x.get("is_representative")), members[0])
            rep["cluster_size"] = len(members)
            reps.append(rep)

        for item in singletons:
            item["cluster_size"] = int(item.get("cluster_size", 1) or 1)
            reps.append(item)

        # Rank clusters by size first, then by representative importance as tie-breaker.
        reps.sort(
            key=lambda x: (
                int(x.get("cluster_size", 1) or 1),
                float(x.get("importance_score", 0.0)),
            ),
            reverse=True,
        )
        return reps

    def render_latest(self, run_id: str, items: list[dict]) -> str:
        generated_at = datetime.utcnow().isoformat()
        reps = self._representative_items(items)
        lines: list[str] = []
        lines.append(f"# News Hub Daily Document\n")
        lines.append(f"- run_id: {run_id}")
        lines.append(f"- generated_at: {generated_at}")
        lines.append(f"- representative_count: {len(reps)}")
        lines.append("")

        for idx, item in enumerate(reps, start=1):
            title = item.get("title_zh_cn") or item.get("title_original", "")
            sentiment_value = float(item.get("sentiment_value", 0.0))
            sentiment_score = float(item.get("sentiment_score", 0.0))
            cid = item.get("cluster_id", "") or f"SINGLE-{idx}"
            csize = int(item.get("cluster_size", 1) or 1)
            hotness = float(item.get("importance_score", 0.0))
            source = item.get("source_name", "unknown")
            full_text = item.get("body_zh_cn") or item.get("body_original", "")
            summary = item.get("digest_text", "")
            lines.append(f"## {idx}. {title}")
            lines.append(f"- cluster_id: {cid}")
            lines.append(f"- cluster_size: {csize}")
            lines.append(f"- hotness: {hotness:.2f}")
            lines.append(f"- sentiment_value(-1~1): {sentiment_value:.4f}")
            lines.append(f"- sentiment_score(value*coef*size): {sentiment_score:.4f}")
            lines.append(f"- source: {source}")
            if item.get("detail_url"):
                lines.append(f"- detail_url: {item['detail_url']}")
            if summary:
                lines.append(f"- summary: {shorten(str(summary), width=3000, placeholder='...')}")
            lines.append("")
            lines.append("### full_text")
            lines.append("")
            lines.append(str(full_text or ""))
            lines.append("\n---\n")

        machine_payload = self.generate_daily_report_json(run_id=run_id, date_key="", items=items, metadata=None)
        lines.append("## machine_readable_json")
        lines.append("```json")
        lines.append(json.dumps(machine_payload, ensure_ascii=False, indent=2))
        lines.append("```")
        return "\n".join(lines)

    def persist_latest(self, document_text: str, date_key: str) -> None:
        out_dir = Path("reports")
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "latest.md").write_text(document_text, encoding="utf-8")
        (out_dir / f"{date_key}.md").write_text(document_text, encoding="utf-8")

    def generate_article_dossier(self, item: dict, cluster_members: list[dict] | None = None) -> dict:
        """
        为单篇文章生成结构化 dossier
        
        Args:
            item: 文章数据字典（包含document, body等信息）
            cluster_members: 同簇其他文章列表（可选）
        
        Returns:
            结构化的文章 dossier 字典
        """
        # 提取基础字段
        article_id = item.get("document_id", "")
        publish_time = item.get("publish_time")
        if publish_time and isinstance(publish_time, datetime):
            publish_time = publish_time.isoformat()
        
        fetch_time = item.get("fetch_time")
        if fetch_time and isinstance(fetch_time, datetime):
            fetch_time = fetch_time.isoformat()
        
        # 生成标签（从多个维度提取）
        tags = []
        if item.get("bucket_type"):
            tags.append(item["bucket_type"])
        if item.get("source_name"):
            tags.append(item["source_name"])
        if item.get("is_representative"):
            tags.append("representative")
        if item.get("cluster_id"):
            tags.append(f"cluster:{item['cluster_id']}")
        
        # 相关文章列表（从同簇成员中提取）
        related_articles = []
        if cluster_members:
            for member in cluster_members:
                if member.get("document_id") != article_id:
                    related_articles.append({
                        "article_id": member.get("document_id"),
                        "title": member.get("title_zh_cn") or member.get("title_original", ""),
                        "similarity": member.get("similarity_score", 0.0),
                    })
        
        # 构建完整 dossier
        dossier = {
            # 基础标识
            "article_id": article_id,
            "date": publish_time or fetch_time,
            
            # 标题和摘要
            "title": item.get("title_zh_cn") or item.get("title_original", ""),
            "title_original": item.get("title_original", ""),
            "summary": item.get("analysis_text_zh") or item.get("digest_text", ""),
            
            # 正文内容
            "full_text": item.get("body_zh_cn") or item.get("body_original", ""),
            "full_text_original": item.get("body_original", ""),
            "body_preview": item.get("body_preview", ""),
            
            # 来源信息
            "source": item.get("source_name", "unknown"),
            "source_doc_id": item.get("source_doc_id", ""),
            "url": item.get("source_url", ""),
            "publish_time": publish_time,
            "fetch_time": fetch_time,
            
            # 分类和标签
            "category": item.get("bucket_type", ""),
            "language": item.get("language_code", "unknown"),
            "tags": tags,
            
            # 聚类和关联
            "cluster_id": item.get("cluster_id", ""),
            "is_representative": bool(item.get("is_representative", False)),
            "related_articles": related_articles,
            
            # 分析评分
            "importance_score": float(item.get("importance_score", 0.0)),
            "sentiment_score": float(item.get("sentiment_score", 50.0)),
            
            # 存储信息
            "storage_mode": item.get("storage_mode", "preview"),
            "raw_object_key": item.get("raw_object_key", ""),
            "normalized_text_hash": item.get("normalized_text_hash", ""),
        }
        
        return dossier

    def generate_daily_report_json(
        self,
        run_id: str,
        date_key: str,
        items: list[dict],
        metadata: dict | None = None,
    ) -> dict:
        """
        生成整体日报的 JSON 结构
        
        Args:
            run_id: 报告运行ID
            items: 所有文章列表
            metadata: 额外的元数据（可选）
        
        Returns:
            整体日报的 JSON 字典
        """
        # 仅保留每个簇的中心文章，并按热度排序。
        representative_items = self._representative_items(items)
        selected_items = representative_items[:100]

        # 按簇分组统计（基于入选前100条）
        clusters = {}
        for item in selected_items:
            cluster_id = item.get("cluster_id", "")
            if cluster_id:
                if cluster_id not in clusters:
                    clusters[cluster_id] = {
                        "cluster_id": cluster_id,
                        "member_count": 0,
                        "representative_article_id": None,
                        "articles": [],
                    }
                clusters[cluster_id]["member_count"] = int(item.get("cluster_size", 1) or 1)
                clusters[cluster_id]["articles"].append(item.get("document_id"))
                if item.get("is_representative"):
                    clusters[cluster_id]["representative_article_id"] = item.get("document_id")
        
        # 统计信息
        stats = {
            "total_articles": len(selected_items),
            "total_articles_all": len(items),
            "clusters_count": len(clusters),
            "representative_count": sum(1 for x in selected_items if x.get("is_representative")),
            "sources": list(set(x.get("source_name", "unknown") for x in selected_items)),
            "categories": list(set(x.get("bucket_type", "") for x in selected_items if x.get("bucket_type"))),
        }

        # Agent主入口：可直接读取前100条，支持“点击 dossier”+“直接读全文”两种模式。
        agent_feed = []
        for item in selected_items:
            article_id = item.get("document_id")
            if not article_id:
                continue
            full_text = item.get("body_zh_cn") or item.get("body_original", "")
            publish_time = item.get("publish_time")
            if publish_time and isinstance(publish_time, datetime):
                publish_time = publish_time.isoformat()
            agent_feed.append(
                {
                    "article_id": article_id,
                    "title": item.get("title_zh_cn") or item.get("title_original", ""),
                    "summary": item.get("analysis_text_zh") or item.get("digest_text", ""),
                    "full_text": full_text,
                    "source": item.get("source_name", "unknown"),
                    "category": item.get("bucket_type", ""),
                    "cluster_id": item.get("cluster_id", ""),
                    "importance_score": float(item.get("importance_score", 0.0)),
                    "sentiment_value": float(item.get("sentiment_value", 0.0)),
                    "sentiment_score": float(item.get("sentiment_score", 0.0)),
                    "cluster_size": int(item.get("cluster_size", 1) or 1),
                    "url": item.get("source_url", ""),
                    "publish_time": publish_time,
                    "dossier_path": f"reports/articles/{date_key}/article_{article_id}.json",
                }
            )

        top_article_ids = [x.get("article_id") for x in agent_feed]
        
        # 构建完整报告
        daily_report = {
            "run_id": run_id,
            "generated_at": datetime.utcnow().isoformat(),
            "metadata": metadata or {},
            "agent_feed_schema": "v2_top100_inline_full_text",
            "statistics": stats,
            "max_items": 100,
            "selected_count": len(agent_feed),
            "clusters": list(clusters.values()),
            "agent_feed": agent_feed,
            "top_articles": top_article_ids,
            "all_article_ids": [x.get("document_id") for x in selected_items],
        }
        
        return daily_report

    def persist_structured_data(
        self,
        run_id: str,
        date_key: str,
        items: list[dict],
        cluster_map: dict[str, list[dict]] | None = None,
        metadata: dict | None = None,
        generate_article_dossiers: bool = False,
    ) -> dict:
        """
        保存所有结构化数据（JSON格式）
        
        Args:
            run_id: 报告运行ID
            date_key: 日期键（YYYY-MM-DD）
            items: 所有文章列表
            cluster_map: 簇ID -> 成员列表的映射（可选）
            metadata: 额外元数据（可选）
        
        Returns:
            保存路径的字典
        """
        out_dir = Path("reports")
        final_dir = out_dir / "final"
        articles_dir = out_dir / "articles" / date_key
        final_dir.mkdir(parents=True, exist_ok=True)
        if generate_article_dossiers:
            articles_dir.mkdir(parents=True, exist_ok=True)
        
        saved_paths = {
            "daily_json": [],
            "article_dossiers": [],
            "document": [],
        }
        
        # 1. 生成整体日报 JSON
        daily_json = self.generate_daily_report_json(run_id, date_key, items, metadata)
        daily_json_path = out_dir / f"{date_key}.json"
        daily_json_path.write_text(json.dumps(daily_json, ensure_ascii=False, indent=2), encoding="utf-8")
        saved_paths["daily_json"].append(str(daily_json_path))
        
        latest_json_path = out_dir / "latest.json"
        latest_json_path.write_text(json.dumps(daily_json, ensure_ascii=False, indent=2), encoding="utf-8")
        saved_paths["daily_json"].append(str(latest_json_path))

        # 1.1 生成单文档输出（人机可读）
        doc_text = self.render_latest(run_id=run_id, items=items)
        latest_doc_path = out_dir / "latest.md"
        latest_doc_path.write_text(doc_text, encoding="utf-8")
        dated_doc_path = out_dir / f"{date_key}.md"
        dated_doc_path.write_text(doc_text, encoding="utf-8")
        final_latest_doc_path = final_dir / "latest.md"
        final_latest_doc_path.write_text(doc_text, encoding="utf-8")
        final_run_doc_path = final_dir / f"document-{run_id}.md"
        final_run_doc_path.write_text(doc_text, encoding="utf-8")
        final_date_doc_path = final_dir / f"{date_key}.md"
        final_date_doc_path.write_text(doc_text, encoding="utf-8")
        saved_paths["document"].extend(
            [
                str(latest_doc_path),
                str(dated_doc_path),
                str(final_latest_doc_path),
                str(final_run_doc_path),
                str(final_date_doc_path),
            ]
        )
        
        # 2. 为每篇文章生成 dossier JSON（默认关闭）
        if generate_article_dossiers:
            cluster_map = cluster_map or {}
            representative_ids = {x.get("article_id") for x in daily_json.get("agent_feed", [])}
            for item in items:
                article_id = item.get("document_id", "")
                if not article_id or article_id not in representative_ids:
                    continue
                
                # 获取同簇文章（用于 related_articles）
                cluster_id = item.get("cluster_id", "")
                cluster_members = cluster_map.get(cluster_id, []) if cluster_id else []
                
                # 生成 dossier
                dossier = self.generate_article_dossier(item, cluster_members)
                
                # 保存到文件
                dossier_path = articles_dir / f"article_{article_id}.json"
                dossier_path.write_text(json.dumps(dossier, ensure_ascii=False, indent=2), encoding="utf-8")
                saved_paths["article_dossiers"].append(str(dossier_path))
        
        print(f"\n✓ 结构化数据已保存:")
        print(f"  - 日报 JSON: {len(saved_paths['daily_json'])} 个文件")
        print(f"  - 文档输出: {len(saved_paths['document'])} 个文件")
        print(f"  - 文章 Dossiers: {len(saved_paths['article_dossiers'])} 个文件")
        if generate_article_dossiers:
            print(f"  - 目录: {articles_dir}")
        
        return saved_paths
