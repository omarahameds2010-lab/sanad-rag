"""BM25 retrieval must see the whole collection, not a 10k-point prefix."""

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import src.retrieval.bm25_index as bm25_index


class FakeQdrant:
    def __init__(self, payloads: list[dict], page_size: int) -> None:
        self.payloads = payloads
        self.page_size = page_size
        self.scroll_calls = 0

    def collection_exists(self, collection: str) -> bool:
        return True

    def get_collection(self, collection: str):
        return SimpleNamespace(points_count=len(self.payloads))

    def scroll(self, collection_name: str, limit: int, with_payload: bool, offset):
        self.scroll_calls += 1
        start = 0 if offset is None else int(offset)
        end = min(start + self.page_size, len(self.payloads))
        points = [SimpleNamespace(payload=payload) for payload in self.payloads[start:end]]
        return points, (None if end >= len(self.payloads) else end)


def _payloads() -> list[dict]:
    return [
        {"chunk_id": f"c{i}", "source_id": "a" if i < 2 else "b", "raw_text": text}
        for i, text in enumerate(
            [
                "alpha shared beta",
                "alpha gamma",
                "delta shared epsilon",
                "zeta eta",
                "theta iota",
            ]
        )
    ]


def test_bm25_scrolls_every_page_and_finds_last_chunk(monkeypatch):
    payloads = _payloads()
    fake = FakeQdrant(payloads, page_size=2)
    monkeypatch.setattr(bm25_index, "get_client", lambda: fake)
    monkeypatch.setattr(bm25_index, "_SCROLL_PAGE_SIZE", 2)
    bm25_index.clear_bm25_cache()

    results = bm25_index.bm25_search("iota", top_k=3, collection="test")

    assert fake.scroll_calls == 3
    assert results[0]["chunk_id"] == "c4"


def test_bm25_matches_diacritized_heritage_text_to_plain_query(monkeypatch):
    payloads = [
        {"chunk_id": "c0", "source_id": "a", "raw_text": "كَتَبَ الشيءَ كِتَاباً."},
        {"chunk_id": "c1", "source_id": "a", "raw_text": "فَلَأَ الشيءَ فَلْأً."},
        {"chunk_id": "c2", "source_id": "a", "raw_text": "بَأَهَ له بَأْهاً."},
        {"chunk_id": "c3", "source_id": "a", "raw_text": "وَخَنَ الشيءَ وَخْناً."},
    ]
    fake = FakeQdrant(payloads, page_size=10)
    monkeypatch.setattr(bm25_index, "get_client", lambda: fake)
    bm25_index.clear_bm25_cache()

    results = bm25_index.bm25_search("كتب؟", top_k=2, collection="test")

    assert results
    assert results[0]["chunk_id"] == "c0"


def test_bm25_cache_reuses_index_and_filter_applies_after_ranking(monkeypatch):
    payloads = _payloads()
    fake = FakeQdrant(payloads, page_size=10)
    monkeypatch.setattr(bm25_index, "get_client", lambda: fake)
    bm25_index.clear_bm25_cache()

    first = bm25_index.bm25_search("shared", top_k=3, collection="test")
    second = bm25_index.bm25_search(
        "shared",
        top_k=3,
        collection="test",
        payload_filter=lambda payload: payload["source_id"] == "b",
    )

    assert fake.scroll_calls == 1  # second call served from cache
    assert {item["chunk_id"] for item in first} == {"c0", "c2"}
    assert [item["chunk_id"] for item in second] == ["c2"]
