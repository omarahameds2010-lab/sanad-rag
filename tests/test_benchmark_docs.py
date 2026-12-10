"""Benchmark documentation must stay machine-consistent with the harness.

The first real run exposed a stale 11-column table header while the append
code wrote 13 columns, which would silently shift every value. These tests
pin the schema so the Markdown cannot drift from the metrics again.
"""

from pathlib import Path

DOC = Path(__file__).parent.parent / "docs" / "benchmark_results.md"


def _table_blocks() -> list[list[str]]:
    lines = DOC.read_text(encoding="utf-8").splitlines()
    blocks: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        if line.startswith("|"):
            current.append(line)
        elif current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return blocks


def _table_lines() -> list[str]:
    """Rows of the canonical harness table(s) only.

    Experiment sections (e.g. the chunking arm table in Run 5) carry their own
    schema on purpose - chunk size, remap outcome, decision - so they are not
    forced into the 13-column harness schema. Only tables whose header is the
    canonical ``| Timestamp | ...`` row are checked here.
    """
    return [
        line
        for block in _table_blocks()
        if block[0].startswith("| Timestamp")
        for line in block
        if set(line) - {"|", "-"} != set()
    ]


def test_benchmark_table_has_13_columns():
    table = _table_lines()
    assert table, "benchmark_results.md must contain the results table"
    widths = {len(line.strip().strip("|").split("|")) for line in table}
    assert widths == {13}, f"inconsistent column count: {widths}"


def test_benchmark_header_matches_script_schema():
    header = next(line for line in _table_lines() if line.startswith("| Timestamp"))
    cells = [cell.strip() for cell in header.strip().strip("|").split("|")]
    assert cells == [
        "Timestamp",
        "Config",
        "Chunker",
        "Reranker",
        "Embedding",
        "LLM",
        "N",
        "Precision@k",
        "Recall@k",
        "p50 latency (s)",
        "p95 latency (s)",
        "Dev-only?",
        "run_id",
    ]
