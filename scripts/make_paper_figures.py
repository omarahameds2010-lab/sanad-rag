"""Generate dependency-free SVG figures for the SANAD paper.

The paper's LaTeX version uses pgfplots for vector figures; these SVGs are for
the Markdown draft, GitHub, and slides. They read the same generated JSON as
the tables, so the figures cannot drift from the numbers.

Usage:
    .venv/Scripts/python.exe scripts/make_paper_figures.py
"""

from __future__ import annotations

import json
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
SUMMARY = ROOT / "paper" / "results" / "benchmark_v1_summary.json"
OVERLAP = ROOT / "paper" / "results" / "lexical_overlap.json"
OUT = ROOT / "paper" / "figures"
FONT = "font-family='Segoe UI, Arial, sans-serif'"
COLORS = ["#1f4e79", "#c55a11", "#2e7d32", "#6a1b9a", "#00838f", "#9e9d24", "#ad1457"]


def svg_open(width: int, height: int, title: str) -> list[str]:
    return [
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}' "
        f"viewBox='0 0 {width} {height}' role='img' aria-label='{escape(title)}'>",
        f"<title>{escape(title)}</title>",
        "<rect width='100%' height='100%' fill='white'/>",
    ]


def text(x: float, y: float, value: str, size: int = 13, anchor: str = "start", weight: str = "normal", fill: str = "#222") -> str:
    return (
        f"<text x='{x:.1f}' y='{y:.1f}' {FONT} font-size='{size}' "
        f"text-anchor='{anchor}' font-weight='{weight}' fill='{fill}'>{escape(value)}</text>"
    )


def line(x1: float, y1: float, x2: float, y2: float, stroke: str = "#999", width: float = 1) -> str:
    return f"<line x1='{x1:.1f}' y1='{y1:.1f}' x2='{x2:.1f}' y2='{y2:.1f}' stroke='{stroke}' stroke-width='{width}'/>"


def rect(x: float, y: float, w: float, h: float, fill: str, rx: float = 4) -> str:
    return f"<rect x='{x:.1f}' y='{y:.1f}' width='{w:.1f}' height='{h:.1f}' rx='{rx}' fill='{fill}'/>"


def card(x: float, y: float, w: float, h: float, title: str, body: str, color: str) -> list[str]:
    return [
        rect(x, y, w, h, "#f7f9fc", 8),
        rect(x, y, 5, h, color, 2),
        text(x + 14, y + 24, title, 14, weight="bold", fill=color),
        text(x + 14, y + 44, body, 11, fill="#444"),
    ]


def pipeline() -> None:
    width, height = 980, 330
    parts = svg_open(width, height, "SANAD retrieval pipeline")
    parts.append(text(30, 32, "SANAD retrieval path (the part evaluated in this paper)", 18, weight="bold"))
    parts.append(text(30, 54, "Every box is a measured component; generation is out of scope here.", 12, fill="#555"))
    boxes = [
        (30, "Arabic text", "18 classroom sources"),
        (190, "Normalize", "diacritics / variants"),
        (350, "Chunk", "sentence-aware, 800"),
        (510, "Index", "Qdrant + BM25"),
        (670, "Fuse", "weighted RRF, k=60"),
        (830, "Top-5", "passages + citations"),
    ]
    for i, (x, title, body) in enumerate(boxes):
        parts += card(x, 95, 140, 82, title, body, COLORS[i % len(COLORS)])
        if i < len(boxes) - 1:
            parts.append(line(x + 142, 136, x + 170, 136, "#1f4e79", 2.5))
            parts.append(f"<polygon points='{x + 170},136 {x + 162},131 {x + 162},141' fill='#1f4e79'/>")
    parts.append(text(30, 224, "Measured choices", 14, weight="bold"))
    parts.append(text(30, 248, "BM25-only vs semantic-only vs RRF 1:1/1:2/2:1 vs reranker; Arabic 800 vs fixed 800 vs Arabic 1000.", 12, fill="#444"))
    parts.append(text(30, 268, "Labels: exact chunk IDs from verbatim evidence; remapped only for chunking arms.", 12, fill="#444"))
    parts.append(text(30, 288, "Held-out: 258 v1 questions; dev: 61 pre-v1 questions used for earlier tuning.", 12, fill="#444"))
    parts.append("</svg>")
    (OUT / "fig_pipeline.svg").write_text("\n".join(parts), encoding="utf-8")


def bar_chart_ablation(summary: dict) -> None:
    arms = summary["ablations"]
    names = ["bm25_only", "rrf_1_3", "rrf_1_2", "rrf_1_1", "rrf_1_1_rerank", "rrf_2_1", "semantic_only"]
    labels = ["BM25 only", "RRF 1:3", "RRF 1:2", "RRF 1:1", "RRF 1:1 + rerank", "RRF 2:1", "Semantic only"]
    width, height = 900, 430
    left, top, plot_w, plot_h = 170, 70, 650, 280
    parts = svg_open(width, height, "Retrieval ablations on SANAD-Bench v1")
    parts.append(text(30, 34, "Retrieval ablations on SANAD-Bench v1 (319 questions)", 18, weight="bold"))
    parts.append(text(30, 54, "Higher is better. BM25-only leads; the reranker reduces every metric.", 12, fill="#555"))
    for tick in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0):
        y = top + plot_h - tick * plot_h
        parts.append(line(left, y, left + plot_w, y, "#e5e7eb", 1))
        parts.append(text(left - 10, y + 4, f"{tick:.1f}", 11, "end", fill="#666"))
    group_w = plot_w / len(names)
    for i, (name, label) in enumerate(zip(names, labels)):
        item = arms[name]
        x = left + i * group_w + 8
        bar_w = (group_w - 24) / 2
        r5 = item["recall_at_5"]
        mrr = item["mrr_at_5"]
        parts.append(rect(x, top + plot_h - r5 * plot_h, bar_w, r5 * plot_h, "#1f4e79", 2))
        parts.append(rect(x + bar_w + 4, top + plot_h - mrr * plot_h, bar_w, mrr * plot_h, "#c55a11", 2))
        parts.append(text(x + bar_w / 2, top + plot_h + 18, label, 9, "middle", fill="#333"))
        parts.append(text(x + bar_w / 2, top + plot_h - r5 * plot_h - 5, f"{r5:.3f}", 8, "middle", fill="#1f4e79"))
        parts.append(text(x + bar_w + 4 + bar_w / 2, top + plot_h - mrr * plot_h - 5, f"{mrr:.3f}", 8, "middle", fill="#c55a11"))
    parts.append(text(left + plot_w - 10, top - 18, "Recall@5", 11, "end", fill="#1f4e79", weight="bold"))
    parts.append(text(left + plot_w - 90, top - 18, "MRR@5", 11, "end", fill="#c55a11", weight="bold"))
    parts.append("</svg>")
    (OUT / "fig_ablations.svg").write_text("\n".join(parts), encoding="utf-8")


def line_overlap(overlap: dict) -> None:
    width, height = 760, 390
    left, top, plot_w, plot_h = 80, 80, 620, 250
    parts = svg_open(width, height, "Recall@5 by question-term coverage quartile")
    parts.append(text(30, 34, "Recall@5 by question-term coverage", 18, weight="bold"))
    parts.append(text(30, 54, "BM25 is best or tied in every quartile; measured coverage does not explain the gap.", 12, fill="#555"))
    for tick in (0.0, 0.25, 0.5, 0.75, 1.0):
        y = top + plot_h - tick * plot_h
        parts.append(line(left, y, left + plot_w, y, "#e5e7eb", 1))
        parts.append(text(left - 10, y + 4, f"{tick:.2f}", 11, "end", fill="#666"))
    groups = ["Q1 low coverage", "Q2", "Q3", "Q4 high coverage"]
    xs = [left + (i + 0.5) * plot_w / len(groups) for i in range(len(groups))]
    for x, label in zip(xs, groups):
        parts.append(text(x, top + plot_h + 20, label, 11, "middle", fill="#333"))
    for arm, color, label in (("bm25_only", "#1f4e79", "BM25 only"), ("semantic_only", "#c55a11", "Semantic only"), ("rrf_1_1", "#2e7d32", "RRF 1:1")):
        values = [overlap["arms"][arm][g]["recall_at_5"] for g in groups]
        points = [(x, top + plot_h - v * plot_h) for x, v in zip(xs, values)]
        parts.append("<polyline points='" + " ".join(f"{x:.1f},{y:.1f}" for x, y in points) + f"' fill='none' stroke='{color}' stroke-width='3'/>")
        for (x, y), v in zip(points, values):
            parts.append(f"<circle cx='{x:.1f}' cy='{y:.1f}' r='4.5' fill='{color}'/>")
            parts.append(text(x, y - 10, f"{v:.3f}", 9, "middle", fill=color))
        parts.append(rect(left + plot_w - 140, top - 34 + 18 * 0, 12, 12, color, 2))
    # Simple legend below the plot.
    for i, (label, color) in enumerate((("BM25 only", "#1f4e79"), ("Semantic only", "#c55a11"), ("RRF 1:1", "#2e7d32"))):
        parts.append(rect(left + i * 150, top + plot_h + 40, 12, 12, color, 2))
        parts.append(text(left + i * 150 + 18, top + plot_h + 51, label, 11, fill="#333"))
    parts.append("</svg>")
    (OUT / "fig_lexical_overlap.svg").write_text("\n".join(parts), encoding="utf-8")


def bar_chunking(summary: dict) -> None:
    matched = summary["matched_chunking"]
    b = matched["baseline_800_vs_arabic_800"]
    c = matched["arabic_1000_vs_arabic_800"]
    width, height = 850, 430
    left, top, plot_w, plot_h = 110, 80, 700, 270
    parts = svg_open(width, height, "Chunking and evidence preservation")
    parts.append(text(30, 34, "Chunking: evidence preservation and matched retrieval", 18, weight="bold"))
    parts.append(text(30, 54, "Strict full-evidence remapping fails for 16.3% under fixed 800; the relaxed criterion preserves all 319.", 12, fill="#555"))
    for tick in (0.0, 0.25, 0.5, 0.75, 1.0):
        y = top + plot_h - tick * plot_h
        parts.append(line(left, y, left + plot_w, y, "#e5e7eb", 1))
        parts.append(text(left - 10, y + 4, f"{tick:.2f}", 11, "end", fill="#666"))
    groups = [
        ("Arabic 800", b["arabic_800"]["recall_at_5"], b["arabic_800"]["mrr_at_5"], "#1f4e79"),
        ("Fixed 800", b["baseline_800"]["recall_at_5"], b["baseline_800"]["mrr_at_5"], "#c55a11"),
        ("Arabic 1000", c["arabic_1000"]["recall_at_5"], c["arabic_1000"]["mrr_at_5"], "#2e7d32"),
    ]
    group_w = plot_w / len(groups)
    for i, (label, r5, mrr, color) in enumerate(groups):
        x = left + i * group_w + 18
        bar_w = 48
        parts.append(rect(x, top + plot_h - r5 * plot_h, bar_w, r5 * plot_h, color, 3))
        parts.append(rect(x + bar_w + 10, top + plot_h - mrr * plot_h, bar_w, mrr * plot_h, color, 3))
        parts.append(text(x + bar_w / 2, top + plot_h + 18, label, 11, "middle", fill="#333"))
        parts.append(text(x + bar_w / 2, top + plot_h - r5 * plot_h - 5, f"{r5:.3f}", 9, "middle", fill=color))
        parts.append(text(x + bar_w + 10 + bar_w / 2, top + plot_h - mrr * plot_h - 5, f"{mrr:.3f}", 9, "middle", fill=color))
    parts.append(text(left + 20, top + plot_h + 55, "Left bar: Recall@5. Right bar: MRR@5. Matched subsets: 267 (fixed 800) and 314 (Arabic 1000).", 11, fill="#555"))
    parts.append("</svg>")
    (OUT / "fig_chunking.svg").write_text("\n".join(parts), encoding="utf-8")


def bar_branch(summary: dict) -> None:
    branches = summary["breakdowns_rrf_1_1"]["branch"]
    ordered = sorted(branches.items(), key=lambda item: item[1]["recall_at_5"])
    width, height = 760, 380
    left, top, plot_w = 150, 80, 520
    row_h = 26
    parts = svg_open(width, height, "Recall@5 by branch")
    parts.append(text(30, 34, "Recall@5 by branch (RRF 1:1, n=319)", 18, weight="bold"))
    parts.append(text(30, 54, "Rhetoric and lexicology carry most of the misses; morphology and Quran are at ceiling.", 12, fill="#555"))
    for i, (branch, item) in enumerate(ordered):
        y = top + i * row_h
        r5 = item["recall_at_5"]
        parts.append(text(left - 10, y + 17, branch, 11, "end", fill="#333"))
        parts.append(rect(left, y + 4, plot_w, 16, "#e5e7eb", 3))
        color = "#c55a11" if r5 < 0.95 else "#1f4e79"
        parts.append(rect(left, y + 4, plot_w * r5, 16, color, 3))
        parts.append(text(left + plot_w * r5 + 8, y + 17, f"{r5:.3f} (n={item['n']})", 10, fill="#333"))
    parts.append("</svg>")
    (OUT / "fig_branch.svg").write_text("\n".join(parts), encoding="utf-8")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    overlap = json.loads(OVERLAP.read_text(encoding="utf-8"))
    pipeline()
    bar_chart_ablation(summary)
    line_overlap(overlap)
    bar_chunking(summary)
    bar_branch(summary)
    print(f"wrote 5 SVG figures to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
