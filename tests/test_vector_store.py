"""Transport-level tests for the Qdrant upsert path."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.retrieval.vector_store import upsert_chunks


class RecordingClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, list]] = []

    def upsert(self, collection_name: str, points: list) -> None:
        self.calls.append((collection_name, points))


def test_upsert_chunks_splits_large_sources_into_bounded_batches():
    client = RecordingClient()
    ids = [f"source_v1::{i}" for i in range(25)]
    vectors = [[0.0, 0.0, 0.0] for _ in ids]
    payloads = [{"raw_text": "نص", "source_id": "source_v1"} for _ in ids]

    upsert_chunks(client, ids, vectors, payloads, collection="test", batch_size=10)

    assert [len(points) for _, points in client.calls] == [10, 10, 5]
    assert all(name == "test" for name, _ in client.calls)
    assert [point.payload["chunk_id"] for _, points in client.calls for point in points] == ids
