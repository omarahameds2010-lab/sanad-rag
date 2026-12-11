"""Scale regression: recall must see the whole tenant, not the newest N rows.

Real bug found while verifying semantic recall: list_memories clamped the
limit to 5000, so once the learned memory passed 5000 entries, recall
silently searched only the newest 5000 and older memories became invisible.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.learning.memory import list_memories


def test_list_memories_is_not_capped_at_5000(tmp_path, monkeypatch):
    monkeypatch.setattr("src.learning.memory.DEFAULT_DB_PATH", tmp_path / "sanad.db")
    listing = list_memories(limit=6000)
    assert listing["limit"] == 6000
