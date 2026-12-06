"""Convert the four OpenITI heritage texts into clean SANAD corpus files.

The raw files are OpenITI mARkdown: ``#`` starts a paragraph, ``~~`` continues
the previous paragraph, ``###`` starts a structural heading, and page/marginal
markers (``PageV...``, ``ms...``) are interleaved with the text.  Feeding that
markup to the embedder would index page numbers and editorial symbols, so this
script removes the markup while preserving:

- book/chapter headings as ``### heading`` lines,
- dictionary entry headings (OpenITI uses ``### $ root``),
- paragraph boundaries,
- the original Arabic wording (no generated text, no paraphrasing).

Raw downloads are kept in ``data/raw/heritage`` and are not indexed.  The
cleaned files in ``data/knowledge`` are the ones listed in the manifest.

Usage:
    python scripts/prepare_heritage.py
    python scripts/prepare_heritage.py --sample
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "heritage"
KNOWLEDGE = ROOT / "data" / "knowledge"

# OpenITI source files and the stable SANAD names derived from them.
SOURCES = {
    "sibawayh_kitab": {
        "raw": "sibawayh_kitab.mARkdown",
        "out": "sibawayh_kitab.txt",
        "title": "الكتاب لسيبويه",
        "author": "سيبويه (ت 180هـ)",
        "edition": "تحقيق عبد السلام محمد هارون، مكتبة الخانجي، القاهرة، ط3 1408هـ/1988م",
        "openiti": "data/0180Sibawayhi/0180Sibawayhi.KitabSibawayhi/0180Sibawayhi.KitabSibawayhi.Shamela0023018-ara1.mARkdown",
        "branch": "nahw",
    },
    "jahiz_bayan": {
        "raw": "jahiz_bayan.completed",
        "out": "jahiz_bayan.txt",
        "title": "البيان والتبيين",
        "author": "الجاحظ (ت 255هـ)",
        "edition": "دار ومكتبة الهلال، بيروت، 1423هـ",
        "openiti": "data/0255Jahiz/0255Jahiz.BayanWaTabyin/0255Jahiz.BayanWaTabyin.Shamela0010614-ara1.completed",
        "branch": "adab",
    },
    "ibn_manzur_lisan": {
        "raw": "ibn_manzur_lisan.mARkdown",
        "out": "ibn_manzur_lisan.txt",
        "title": "لسان العرب",
        "author": "ابن منظور (ت 711هـ)",
        "edition": "دار صادر، بيروت، ط3 1414هـ",
        "openiti": "data/0711IbnManzurIfriqi/0711IbnManzurIfriqi.LisanCarab/0711IbnManzurIfriqi.LisanCarab.Shamela0001687-ara1.mARkdown",
        "branch": "lugha",
    },
    "zabidi_taj": {
        "raw": "zabidi_taj.ara1",
        "out": "zabidi_taj.txt",
        "title": "تاج العروس من جواهر القاموس",
        "author": "مرتضى الزبيدي (ت 1205هـ)",
        "edition": "دار الهداية",
        "openiti": "data/1205MurtadaZabidi/1205MurtadaZabidi.TajCarus/1205MurtadaZabidi.TajCarus.Shamela0007030-ara1",
        "branch": "lugha",
    },
}

PAGE_MARKER = re.compile(r"^#?\s*PageV\d+P\d+\s*$")
PAGE_INLINE = re.compile(r"\bPageV\d+P\d+\b")
MS_MARKER = re.compile(r"\bms\d+\b")
FOOTNOTE_MARKERS = re.compile(r"(?:\(\d+\)|«\d+»|\[\d+\])")
ZERO_WIDTH = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]")
SPACE = re.compile(r"[ \t]+")


def _clean_inline(text: str) -> str:
    """Remove OpenITI/page markers from a text fragment, keep the Arabic."""
    text = PAGE_INLINE.sub(" ", text)
    text = MS_MARKER.sub(" ", text)
    text = FOOTNOTE_MARKERS.sub(" ", text)
    text = text.replace("%~%", " ")
    text = ZERO_WIDTH.sub("", text)
    text = text.replace("~~", " ")
    return SPACE.sub(" ", text).strip()


def clean_openiti(text: str) -> str:
    """Return a clean, paragraph-structured text from OpenITI mARkdown."""
    lines = text.splitlines()
    blocks: list[str] = []
    paragraph: list[str] = []
    in_meta = False

    def flush_paragraph() -> None:
        nonlocal paragraph
        if paragraph:
            joined = _clean_inline(" ".join(paragraph))
            if joined:
                blocks.append(joined)
            paragraph = []

    for raw_line in lines:
        line = raw_line.rstrip()
        stripped = line.strip()

        if stripped.startswith("#META#"):
            if stripped.startswith("#META#Header#End#"):
                in_meta = False
            else:
                in_meta = True
            continue
        if in_meta:
            continue
        if not stripped:
            flush_paragraph()
            continue
        if PAGE_MARKER.match(stripped):
            flush_paragraph()
            continue

        if stripped.startswith("###"):
            flush_paragraph()
            heading = stripped[3:].strip()
            heading = heading.lstrip("|$ ").strip()
            heading = _clean_inline(heading)
            # OpenITI's first line is ``######OpenITI#``; its paratext marker
            # is ``### |PARATEXT|``. Neither is book content.
            if heading.startswith("###OpenITI") or heading.startswith("PARATEXT"):
                continue
            if heading:
                blocks.append(f"### {heading}")
            continue

        if stripped.startswith("~~"):
            paragraph.append(stripped[2:].strip())
            continue

        if stripped.startswith("#"):
            flush_paragraph()
            body = stripped[1:].strip()
            if body:
                paragraph.append(body)
            continue

        # A few OpenITI files wrap a page marker inside a paragraph line.
        if PAGE_INLINE.fullmatch(stripped):
            continue
        paragraph.append(stripped)

    flush_paragraph()

    # Collapse accidental duplicate blank separators while keeping block order.
    out: list[str] = []
    for block in blocks:
        block = block.strip()
        if not block:
            continue
        if out and out[-1] == block:
            continue
        out.append(block)
    return "\n\n".join(out).strip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", action="store_true", help="Print a short sample only")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    for key, spec in SOURCES.items():
        raw_path = RAW / spec["raw"]
        if not raw_path.exists():
            print(f"Missing raw file: {raw_path}", file=sys.stderr)
            return 1
        raw_text = raw_path.read_text(encoding="utf-8-sig", errors="replace")
        cleaned = clean_openiti(raw_text)
        out_path = KNOWLEDGE / spec["out"]
        out_path.write_text(cleaned, encoding="utf-8", newline="\n")
        print(
            f"{key:20} {len(raw_text):>12,} raw chars -> "
            f"{len(cleaned):>12,} clean chars, {cleaned.count(chr(10)) + 1:>7,} lines"
        )
        if args.sample:
            print("--- sample ---")
            print("\n".join(cleaned.splitlines()[:20]))
            print("--- end sample ---")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
