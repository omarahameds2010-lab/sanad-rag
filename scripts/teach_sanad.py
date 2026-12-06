"""Teach SANAD from a knowledge bank (offline, no API server needed).

Reads JSON (``{"memories": [...]}`` or a bare list) or JSONL files and loads
them into the durable learned-memory store. Teaching is idempotent: entries
already known (same normalized question+content) are counted as duplicates,
so re-running after editing the bank only adds what changed.

Examples:
  .venv/Scripts/python scripts/teach_sanad.py --dry-run
  .venv/Scripts/python scripts/teach_sanad.py
  .venv/Scripts/python scripts/teach_sanad.py --file data/learning/my_bank.json --branch nahw
  .venv/Scripts/python scripts/teach_sanad.py --stats
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.learning.memory import memory_stats, teach_many  # noqa: E402

DEFAULT_BANK_GLOB = "data/learning/*.json"


def load_entries(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return []
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    data = json.loads(text)
    if isinstance(data, dict):
        return list(data.get("memories") or data.get("entries") or [])
    if isinstance(data, list):
        return data
    raise ValueError(f"{path}: expected a list or an object with a 'memories' list")


def main() -> int:
    parser = argparse.ArgumentParser(description="Teach SANAD from knowledge-bank files")
    parser.add_argument("--file", action="append", default=None,
                        help="bank file (repeatable). Default: data/learning/*.json")
    parser.add_argument("--branch", default=None,
                        help="force this branch for entries that do not set one")
    parser.add_argument("--db", default=None,
                        help="SQLite path (default: data/sanad.db)")
    parser.add_argument("--dry-run", action="store_true",
                        help="load and validate files, print counts, write nothing")
    parser.add_argument("--stats", action="store_true",
                        help="print current memory stats and exit")
    args = parser.parse_args()

    db_path = Path(args.db) if args.db else None
    if args.stats:
        print(json.dumps(memory_stats(db_path), ensure_ascii=False, indent=2))
        return 0

    files = [Path(f) for f in args.file] if args.file else sorted(ROOT.glob(DEFAULT_BANK_GLOB))
    files = [f if f.is_absolute() else ROOT / f for f in files]
    if not files:
        print("No bank files found.")
        return 2

    entries: list[dict] = []
    for path in files:
        if not path.is_file():
            print(f"ERROR: file not found: {path}")
            return 2
        loaded = load_entries(path)
        print(f"{path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}: {len(loaded)} entries")
        entries.extend(loaded)

    if args.dry_run:
        by_branch: dict[str, int] = {}
        for entry in entries:
            branch = entry.get("branch") or args.branch or "unassigned"
            by_branch[branch] = by_branch.get(branch, 0) + 1
        print(f"DRY RUN: {len(entries)} entries, nothing written. By branch: {by_branch}")
        return 0

    summary = teach_many(entries, branch=args.branch, db_path=db_path)
    print(
        f"DONE: taught={summary['taught']} duplicates={summary['duplicates']} "
        f"invalid={summary['invalid']}"
    )
    for error in summary["errors"]:
        print(f"  invalid {error}")
    print(json.dumps(memory_stats(db_path), ensure_ascii=False, indent=2))
    return 1 if summary["invalid"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
