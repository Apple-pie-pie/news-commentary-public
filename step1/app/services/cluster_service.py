from __future__ import annotations

from collections import defaultdict
import math
import time
from tqdm import tqdm

from app.models.bge_embedder import BGEEmbedder
from app.models.reranker import Reranker


def _cos_sim(a: list[float], b: list[float]) -> float:
    if not a or not b:
        return 0.0
    n = min(len(a), len(b))
    aa = a[:n]
    bb = b[:n]
    dot = sum(x * y for x, y in zip(aa, bb))
    na = math.sqrt(sum(x * x for x in aa))
    nb = math.sqrt(sum(y * y for y in bb))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


class ClusterService:
    def __init__(
        self,
        bge_model: str = "BAAI/bge-m3",
        reranker_model: str = "BAAI/bge-reranker-v2-m3",
        similarity_min: float = 0.84,
        rerank_similarity_upper: float = 0.94,
        rerank_min: float = 0.60,
        no_bucket: bool = False,
        embed_batch_size: int | None = None,
        rerank_batch_size: int = 256,
        use_reranker: bool = False,
    ) -> None:
        self.embedder = BGEEmbedder(model_name=bge_model, batch_size=embed_batch_size)
        self.use_reranker = bool(use_reranker)
        self.reranker = (
            Reranker(model_name=reranker_model, batch_size=rerank_batch_size) if self.use_reranker else None
        )
        self.similarity_min = similarity_min
        self.rerank_similarity_upper = rerank_similarity_upper
        self.rerank_min = rerank_min
        self.no_bucket = no_bucket
        self.rerank_batch_size = max(1, int(rerank_batch_size))

    def run(self, items: list[dict]) -> tuple[list[dict], dict[str, list[dict]]]:
        print(f"\n[聚类] 开始处理 {len(items)} 条数据...")
        
        grouped: dict[str, list[dict]] = defaultdict(list)
        if self.no_bucket:
            for item in items:
                item["bucket_type"] = "ALL"
                grouped["ALL"].append(item)
        else:
            for item in items:
                bucket = self._bucket_for_source(item.get("source_name", ""))
                item["bucket_type"] = bucket
                grouped[bucket].append(item)

        clusters: dict[str, list[dict]] = {}
        bucket_items = list(grouped.items())
        print(f"[聚类] 共 {len(bucket_items)} 个桶待处理")

        for bucket_idx, (bucket, rows) in enumerate(bucket_items, start=1):
            bucket_started = time.perf_counter()
            print(f"\n[聚类] 桶进度 {bucket_idx}/{len(bucket_items)}: {bucket}，输入 {len(rows)} 条")
            
            # Stage-1 exact dedup.
            deduped: list[dict] = []
            seen = set()
            for row in rows:
                key = (
                    row.get("source_url", ""),
                    row.get("source_name", ""),
                    row.get("normalized_text_hash", ""),
                )
                if key in seen:
                    continue
                seen.add(key)
                deduped.append(row)

            if not deduped:
                print(f"[聚类] {bucket} 去重后为空，跳过")
                continue

            print(f"[聚类] {bucket} 去重后 {len(deduped)} 条")

            print(f"[聚类] 生成 embedding 向量...")
            texts = [x.get("analysis_text_zh", "") for x in deduped]
            print(f"  开始嵌入 {len(texts)} 条文本（批量模式）...")
            print(f"  Embedding batch_size={self.embedder.batch_size}")
            vecs = self.embedder.encode(texts)
            print(f"  Embedding 完成，得到 {len(vecs)} 个向量")

            parent = list(range(len(deduped)))

            def find(x: int) -> int:
                while parent[x] != x:
                    parent[x] = parent[parent[x]]
                    x = parent[x]
                return x

            def union(a: int, b: int) -> None:
                ra, rb = find(a), find(b)
                if ra != rb:
                    parent[rb] = ra

            print(f"[聚类] 计算相似度并聚类 {len(deduped)} 条...")
            total_pairs = len(deduped) * (len(deduped) - 1) // 2
            print(f"[聚类] {bucket} 需比较 {total_pairs} 对")
            compared = 0
            merged = 0
            rerank_used = 0
            checkpoint_step = 100000

            try:
                import torch

                use_cuda = torch.cuda.is_available()
                device = torch.device("cuda" if use_cuda else "cpu")
                if use_cuda:
                    free_bytes, total_bytes = torch.cuda.mem_get_info()
                    print(
                        f"[聚类] GPU 模式: {torch.cuda.get_device_name(0)}, "
                        f"显存可用 {free_bytes / (1024**3):.1f}GB / {total_bytes / (1024**3):.1f}GB"
                    )
                else:
                    print("[聚类] 未检测到 CUDA，降级到 CPU 相似度预筛")

                with tqdm(total=3, desc=f"  {bucket} 预筛", unit="步", leave=True, dynamic_ncols=True) as prep:
                    v = torch.tensor(vecs, dtype=torch.float16 if use_cuda else torch.float32, device=device)
                    v = torch.nn.functional.normalize(v, p=2, dim=1)
                    prep.update(1)

                    tri = torch.triu_indices(v.shape[0], v.shape[0], offset=1, device=device)
                    sims = (v[tri[0]] * v[tri[1]]).sum(dim=1)
                    prep.update(1)

                    if self.use_reranker:
                        direct_mask = sims > self.rerank_similarity_upper
                        rerank_mask = (sims >= self.similarity_min) & (sims <= self.rerank_similarity_upper)
                    else:
                        direct_mask = sims >= self.similarity_min
                        rerank_mask = sims < -2.0  # always false

                    direct_i = tri[0][direct_mask].cpu().tolist()
                    direct_j = tri[1][direct_mask].cpu().tolist()
                    rerank_i = tri[0][rerank_mask].cpu().tolist()
                    rerank_j = tri[1][rerank_mask].cpu().tolist()
                    prep.update(1)

                compared = total_pairs
                if self.use_reranker:
                    print(
                        f"[聚类] 预筛完成: 直接合并候选 {len(direct_i)} 对, "
                        f"需rerank {len(rerank_i)} 对"
                    )
                else:
                    print(f"[聚类] 预筛完成: 直接合并候选 {len(direct_i)} 对（已禁用reranker）")

                if direct_i:
                    with tqdm(total=len(direct_i), desc=f"  {bucket} 直接合并", unit="对", leave=False) as pbar_direct:
                        for a, b in zip(direct_i, direct_j):
                            union(a, b)
                            merged += 1
                            pbar_direct.update(1)

                rerank_used = len(rerank_i)
                if self.use_reranker and rerank_i and self.reranker is not None:
                    pairs_for_rerank = [(texts[a], texts[b]) for a, b in zip(rerank_i, rerank_j)]
                    with tqdm(
                        total=len(pairs_for_rerank),
                        desc=f"  {bucket} Rerank",
                        unit="对",
                        dynamic_ncols=True,
                        leave=True,
                        mininterval=0.5,
                    ) as pbar_rerank:
                        for start in range(0, len(pairs_for_rerank), self.rerank_batch_size):
                            chunk_pairs = pairs_for_rerank[start : start + self.rerank_batch_size]
                            chunk_i = rerank_i[start : start + self.rerank_batch_size]
                            chunk_j = rerank_j[start : start + self.rerank_batch_size]
                            chunk_scores = self.reranker.score_pairs(chunk_pairs)
                            for a, b, rr in zip(chunk_i, chunk_j, chunk_scores):
                                if rr >= self.rerank_min:
                                    union(a, b)
                                    merged += 1
                            pbar_rerank.update(len(chunk_pairs))

                            if pbar_rerank.n % checkpoint_step == 0:
                                pct = (pbar_rerank.n / max(1, len(pairs_for_rerank))) * 100.0
                                print(
                                    f"[聚类] {bucket} rerank检查: {pbar_rerank.n}/{len(pairs_for_rerank)} ({pct:.1f}%), "
                                    f"候选合并 {merged}"
                                )

            except Exception as gpu_err:
                print(f"[聚类] GPU预筛失败，回退到逐对计算: {gpu_err}")
                with tqdm(
                    total=total_pairs,
                    desc=f"  {bucket} 聚类",
                    unit="对",
                    dynamic_ncols=True,
                    leave=True,
                    mininterval=0.5,
                ) as pbar:
                    for i in range(len(deduped)):
                        rerank_pairs: list[tuple[str, str]] = []
                        rerank_ij: list[tuple[int, int]] = []
                        for j in range(i + 1, len(deduped)):
                            compared += 1
                            sim = _cos_sim(vecs[i], vecs[j])
                            if sim < self.similarity_min:
                                pbar.update(1)
                                continue
                            if self.use_reranker and (self.similarity_min <= sim <= self.rerank_similarity_upper):
                                rerank_pairs.append((texts[i], texts[j]))
                                rerank_ij.append((i, j))
                                continue

                            union(i, j)
                            merged += 1
                            pbar.update(1)

                        if self.use_reranker and rerank_pairs and self.reranker is not None:
                            rerank_used += len(rerank_pairs)
                            for start in range(0, len(rerank_pairs), self.rerank_batch_size):
                                chunk_pairs = rerank_pairs[start : start + self.rerank_batch_size]
                                chunk_ij = rerank_ij[start : start + self.rerank_batch_size]
                                chunk_scores = self.reranker.score_pairs(chunk_pairs)
                                for (a, b), rr in zip(chunk_ij, chunk_scores):
                                    if rr >= self.rerank_min:
                                        union(a, b)
                                        merged += 1
                                    pbar.update(1)

            group_map: dict[int, list[int]] = defaultdict(list)
            for idx in range(len(deduped)):
                group_map[find(idx)].append(idx)

            print(f"\n[聚类] {bucket} 桶生成 {len(group_map)} 个簇")
            max_preview = 10
            for cidx, members in enumerate(group_map.values(), start=1):
                cluster_id = f"{bucket}-{cidx}"
                # Representative = member with highest mean cosine similarity
                # to all members in this cluster (cluster medoid).
                rep = members[0]
                if len(members) > 1:
                    best_score = -1.0
                    for cand in members:
                        sim_sum = 0.0
                        for other in members:
                            sim_sum += _cos_sim(vecs[cand], vecs[other])
                        mean_sim = sim_sum / len(members)
                        if mean_sim > best_score:
                            best_score = mean_sim
                            rep = cand

                rep_title = (deduped[rep].get("title_zh_cn") or deduped[rep].get("title_original", ""))[:50]
                if cidx <= max_preview:
                    print(f"  簇 {cidx}: {len(members)} 条 - {rep_title}...")
                for item_index in members:
                    row = deduped[item_index]
                    row["cluster_id"] = cluster_id
                    row["is_representative"] = item_index == rep
                    row["similarity_to_rep"] = float(_cos_sim(vecs[item_index], vecs[rep]))
                clusters[cluster_id] = [deduped[i] for i in members]

            if len(group_map) > max_preview:
                print(f"  ... 其余 {len(group_map) - max_preview} 个簇已省略")

            bucket_elapsed = time.perf_counter() - bucket_started
            print(
                f"[聚类] {bucket} 完成: {len(group_map)} 簇, 比较 {compared} 对, "
                f"候选合并 {merged}, rerank触发 {rerank_used}, 耗时 {bucket_elapsed:.1f}s"
            )

        print(f"[聚类] 完成，共生成 {len(clusters)} 个簇")
        return items, clusters

    @staticmethod
    def _bucket_for_source(source_name: str) -> str:
        if source_name == "tushare":
            return "CN_WEB"
        return "CN_WEB"
