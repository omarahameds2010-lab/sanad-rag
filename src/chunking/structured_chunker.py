"""Structure-aware chunking for the heritage corpus.

Classical Arabic books are not uniform prose.  Dictionaries have one section
per root/headword; grammar and adab books have explicit ``###`` chapter
headings.  The flat Arabic chunker is still used for the body, but this module
keeps each chunk attached to its nearest heading so a retrieved passage is
citable as "لسان العرب — مادة: كتب" rather than an anonymous 800-character
slice.

The output is deliberately still a flat list of ``Chunk`` objects.  The
heritage sources are indexed into the existing 1024-dimensional collection;
this is a segmentation improvement, not a new retrieval architecture.
"""

from __future__ import annotations

import re

from src.chunking.arabic_chunker import Chunk
from src.chunking.arabic_chunker import chunk_text as arabic_chunk_text

HEADING_PREFIX = "### "


def _heading_label(heading: str, limit: int = 180) -> str:
    """Use the dictionary root/chapter label, not the whole first sentence."""
    label = heading.split(":", 1)[0].strip()
    if not label:
        label = heading.strip()
    if len(label) <= limit:
        return label
    shortened = label[:limit].rsplit(" ", 1)[0].strip()
    return shortened or label[:limit]


def _split_sections(text: str) -> list[tuple[str | None, str]]:
    """Split on ``###`` headings while retaining the heading as a label."""
    sections: list[tuple[str | None, str]] = []
    heading: str | None = None
    body: list[str] = []

    def flush() -> None:
        nonlocal heading, body
        if heading is not None or body:
            sections.append((heading, "\n\n".join(body).strip()))
        heading = None
        body = []

    for block in re.split(r"\n\s*\n", text):
        block = block.strip()
        if not block:
            continue
        if block.startswith(HEADING_PREFIX):
            flush()
            heading = block[len(HEADING_PREFIX) :].strip()
        else:
            body.append(block)
    flush()
    return sections


def chunk_text(
    text: str,
    max_chunk_chars: int = 800,
    overlap_sentences: int = 0,
    metadata: dict | None = None,
) -> list[Chunk]:
    """Chunk text by structural section, then by Arabic sentence boundaries.

    ``overlap_sentences`` is accepted for compatibility with the ingestion
    pipeline.  Section-aware chunks deliberately do not overlap: repeating a
    whole dictionary entry across adjacent chunks adds noise and duplicate
    citations without adding context.
    """
    metadata = dict(metadata or {})
    sections = _split_sections(text)
    if not sections:
        return []

    chunks: list[Chunk] = []
    chunk_index = 0

    for heading, body in sections:
        if heading is None:
            # Preface or text before the first heading.  The normal Arabic
            # chunker is the safest fallback because there is no label.
            for part in arabic_chunk_text(
                body,
                max_chunk_chars=max_chunk_chars,
                overlap_sentences=overlap_sentences,
                metadata=metadata,
            ):
                part.metadata = {**metadata, "section": ""}
                chunks.append(part)
                chunk_index += 1
            continue

        label = _heading_label(heading)
        body = body.strip()
        if not body:
            # A bare chapter heading such as ``[باب عيوب البيان]`` is a
            # navigation label, not a retrievable passage. Keep short
            # dictionary entries that carry a definition after a colon.
            if ":" not in heading and len(heading) < 80:
                continue
            full = heading
        else:
            full = f"{heading}\n\n{body}".strip()
        if len(full) <= max_chunk_chars:
            chunks.append(
                Chunk(
                    text=full,
                    start_sentence_idx=chunk_index,
                    end_sentence_idx=chunk_index,
                    metadata={**metadata, "section": label},
                )
            )
            chunk_index += 1
            continue

        # Leave room for the heading label on every continuation chunk.
        budget = max_chunk_chars - max(len(heading), len(label)) - 2
        body_to_chunk = body or heading
        first_prefix = heading
        if budget < 200:
            # The heading is too long to use as a prefix. Keep its text in
            # the body and use the short label on every chunk instead.
            first_prefix = label
            body_to_chunk = f"{heading}\n\n{body}".strip()
            budget = max(200, max_chunk_chars - len(label) - 2)
        parts = arabic_chunk_text(
            body_to_chunk,
            max_chunk_chars=budget,
            overlap_sentences=0,
            metadata=metadata,
        )
        for part_index, part in enumerate(parts):
            prefix = first_prefix if part_index == 0 else label
            chunk_text_value = f"{prefix}\n{part.text}".strip()
            chunks.append(
                Chunk(
                    text=chunk_text_value,
                    start_sentence_idx=chunk_index,
                    end_sentence_idx=chunk_index,
                    metadata={**metadata, "section": label},
                )
            )
            chunk_index += 1

    # A four-character heading is a table-of-contents residue, not a passage.
    return [chunk for chunk in chunks if len(chunk.text.strip()) >= 20]
