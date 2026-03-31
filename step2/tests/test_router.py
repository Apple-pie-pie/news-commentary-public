from app.agent_pipeline.router import route_news
from app.agent_pipeline.schemas import NewsRecord, NormalizedNews


def _item(i: int, score: float, cluster: str) -> NormalizedNews:
    record = NewsRecord(
        article_id=f"id-{i}",
        title="t",
        summary="s",
        full_text="x" * 500,
        source="src",
        category="cat",
        cluster_id=cluster,
        importance_score=score,
        url="u",
        publish_time="p",
    )
    return NormalizedNews(record=record, analysis_input_text="txt", normalized_related=[])


def test_router_selects_expected_count():
    items = [_item(i, 1 - i * 0.01, f"c{i%3}") for i in range(30)]
    result = route_news(items, top_k=12, extra_k=8, max_items=20, min_text_length=200)
    assert len(result.deep_analysis_items) <= 20
    assert len(result.deep_analysis_items) >= 12
