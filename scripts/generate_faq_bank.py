"""Generate a large colloquial FAQ bank (students + parents) with Gemini.

Validated, resumable, append-only - same gate philosophy as
generate_exam_bank.py, but for conversational questions instead of exam
items: no grade/subject/form schema, just {question, content} in Egyptian
Arabic with a clear answer.

Usage:
    python scripts/generate_faq_bank.py --limit 20       # pilot
    python scripts/generate_faq_bank.py --target 2000    # full run
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from src.ingestion.normalize import normalize_for_retrieval  # noqa: E402

OUT = ROOT / "data" / "exam_bank" / "faq_bank.jsonl"

PROMPT = """أنت مساعد تعليمي مصري بيتكلم عامية مصرية بسيطة ومحترمة.
اكتب بالضبط {n} سؤال من أسئلة الطلبة وأولياء الأمور في المدرسة والدراسة والأسرة، وكل سؤال في سطر JSON مستقل:
{{"question":"السؤال بالعامية المصرية","content":"إجابة واضحة مفيدة بالفصحى المبسطة، من 2 إلى 5 جمل"}}

شروط:
- نوع الأسئلة: طالب (مذاكرة، امتحان، فهم درس، خوف، تركيز، وقت، مدرس، زملاء، اختيار تخصص) وولي أمر (متابعة الابن، الضغط، الامتحانات، المصروف، الهاتف، غياب، تواصل مع المدرسة).
- السؤال عامي طبيعي (إزاي، إيه، ليه، فين، أعمل إيه، عايز...)، والإجابة عملية ومحددة ومحترمة.
- لا أسئلة سياسية ولا فتاوى شخصية ولا تشخيص طبي؛ لو سؤال صحة نفسية خطير وجّه لشخص موثوق أو مختص.
- لا تكرار، ولا سؤال غامض، ولا كلام حشو.
- الإجابة لا تتجاوز 400 حرف، والسؤال لا يتجاوز 200 حرف.
"""


def log(msg: str) -> None:
    print(msg, flush=True)


def load_seen(path: Path) -> set[str]:
    seen: set[str] = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if item.get("question"):
                seen.add(normalize_for_retrieval(item["question"]))
    return seen


def validate(item, seen: set[str]) -> tuple[dict | None, str]:
    if not isinstance(item, dict):
        return None, "not-an-object"
    question = (item.get("question") or "").strip()
    content = (item.get("content") or "").strip()
    if not question or not content:
        return None, "missing-field"
    if not (8 <= len(question) <= 200):
        return None, "question-length"
    if not (15 <= len(content) <= 400):
        return None, "content-length"
    blob = question + content
    if "\ufffd" in blob:
        return None, "mojibake"
    letters = [ch for ch in blob if ch.isalpha()]
    if letters:
        arabic = sum(1 for ch in letters if "\u0600" <= ch <= "\u06ff")
        if arabic / len(letters) < 0.6:
            return None, "not-mostly-arabic"
    key = normalize_for_retrieval(question)
    if key in seen:
        return None, "duplicate"
    seen.add(key)
    return {
        "question": question,
        "content": content,
        "branch": "misc",
        "kind": "qa",
        "source": "gemini-generated-faq",
        "tags": ["سؤال طالب", "عامية"],
    }, "ok"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=int, default=2000)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--batch", type=int, default=25)
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    seen = load_seen(out)
    log(f"FAQ bank: {out} | existing: {len(seen)} | target: {args.target}")

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        log("ERROR: GEMINI_API_KEY is not set (.env).")
        return 2
    from google import genai

    client = genai.Client(api_key=api_key)
    model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")

    new_count = 0
    rejects: dict[str, int] = {}
    started = time.perf_counter()
    while len(seen) < args.target and (args.limit is None or new_count < args.limit):
        try:
            response = client.models.generate_content(
                model=model, contents=PROMPT.format(n=args.batch)
            )
            raw = response.text or ""
        except Exception as exc:
            log(f"  generation error: {type(exc).__name__}: {exc} (retrying in 20s)")
            time.sleep(20)
            continue
        with open(out, "a", encoding="utf-8") as f:
            for line in raw.splitlines():
                line = re.sub(r"^```(?:json)?|```$", "", line.strip()).strip()
                if not line.startswith("{"):
                    continue
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    rejects["bad-json"] = rejects.get("bad-json", 0) + 1
                    continue
                memory, reason = validate(item, seen)
                rejects[reason] = rejects.get(reason, 0) + 1
                if memory is None:
                    continue
                f.write(json.dumps(memory, ensure_ascii=False) + "\n")
                f.flush()
                new_count += 1
                if args.limit is not None and new_count >= args.limit:
                    break
        log(f"  +{new_count} new | total {len(seen)} | {time.perf_counter()-started:.0f}s | rejects {rejects}")
    log(f"DONE: {new_count} new FAQ questions this run, {len(seen)} total.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
