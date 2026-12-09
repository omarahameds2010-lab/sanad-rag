"""Generate a large Arabic exam bank with Gemini, validated and resumable.

Why a generator instead of hand-writing 3000 items: volume at that scale
cannot be hand-authored in one pass without quality collapsing. The model
produces candidates; this script is the gate:
- strict JSONL schema (grade/subject/form/question/content/branch/tags),
- Arabic quality checks (no U+FFFD, minimum Arabic ratio, length bounds),
- question-level dedup (normalized) within the bank and across runs,
- append-only output, so a crash resumes by re-reading validated lines.

The output is machine-generated (source tag "gemini-generated") and should
be reviewed by a teacher before being treated as an authority. Teaching it
into SANAD's memory is a separate explicit step:
    python scripts/teach_sanad.py --file data/exam_bank/exam_bank.jsonl

Usage:
    python scripts/generate_exam_bank.py --limit 20          # pilot
    python scripts/generate_exam_bank.py --target 3000       # full run
    python scripts/generate_exam_bank.py --subject nahw --limit 200
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from src.ingestion.normalize import normalize_for_retrieval  # noqa: E402

OUT = ROOT / "data" / "exam_bank" / "exam_bank.jsonl"
SUBJECTS = ("نحو", "بلاغة", "نصوص")
FORMS = ("إعراب", "استخراج", "تحويل", "صورة بيانية", "أسلوب", "فهم نص")
GRADES = (
    "ثانية ابتدائي", "ثالثة ابتدائي", "رابعة ابتدائي", "خامسة ابتدائي", "سادسة ابتدائي",
    "أولى إعدادي", "ثانية إعدادي", "ثالثة إعدادي", "أولى ثانوي", "ثانية ثانوي", "ثالثة ثانوي",
)
BRANCH = {"نحو": "nahw", "بلاغة": "balagha", "نصوص": "adab"}

PROMPT = """أنت واضع أسئلة امتحانات لغة عربية خبير للمرحلة الابتدائية والإعدادية والثانوية في مصر.
أنتج بالضبط {n} سؤالًا، كل سؤال في سطر JSON مستقل، بلا أي نص قبله أو بعده، بالمفاتيح:
{{"grade":"من {grades}","subject":"نحو أو بلاغة أو نصوص","form":"من {forms}","question":"...","content":"الإجابة النموذجية مع خطوات مختصرة"}}

شروط صارمة:
- النحو: جملة عربية فصيحة قصيرة ثم مطلوب من أشكال (أعرب ما تحته خط أو كلمة محددة / استخرج فاعلًا أو مفعولًا أو حالًا أو تمييزًا أو نعتًا / حوّل معلومًا إلى مجهول أو اسمية إلى فعلية أو مفردًا إلى جمع...). والإجابة تشمل الإعراب كاملًا أو سبب التحويل.
- البلاغة: مقتطف قرآني أو بيت مشهور أو جملة بليغة، ثم سؤال عن الصورة (تشبيه/استعارة/كناية/مجاز) أو المحسن أو الأسلوب، والإجابة تذكر النوع والطرفين والأثر.
- النصوص: فقرة قصيرة من إنشائك أو مقتطف قرآني/شعري قصير، ثم سؤال فهم أو تذوق مع إجابة مستخرجة من النص.
- لا تنسب بيتًا لشاعر إلا إذا كنت متأكدًا، ولا تخترع آية.
- نوّع بين الصفوف والأنواع والأشكال، ولا تكرر السؤال بصيغ متقاربة.
- الإجابة عربية فصيحة، محددة، لا تتجاوز 400 حرف، والسؤال لا يتجاوز 300 حرف.
- لا تضع أسئلة غامضة أو متعددة الاحتمال، ولا أسئلة عن الخلاف الفقهي أو السياسي.
"""


def log(msg: str) -> None:
    print(msg, flush=True)


def load_seen(path: Path) -> set[str]:
    seen: set[str] = set()
    if not path.exists():
        return seen
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue  # a crash may leave one partial line; skip it
            if isinstance(item, dict) and item.get("question"):
                seen.add(normalize_for_retrieval(item["question"]))
    return seen


def validate(item, seen: set[str]) -> tuple[dict | None, str]:
    if not isinstance(item, dict):
        return None, "not-an-object"
    required = ("grade", "subject", "form", "question", "content")
    if any(not isinstance(item.get(key), str) or not item[key].strip() for key in required):
        return None, "missing-field"
    if item["grade"] not in GRADES:
        return None, "bad-grade"
    if item["subject"] not in SUBJECTS:
        return None, "bad-subject"
    if item["form"] not in FORMS:
        return None, "bad-form"
    question = item["question"].strip()
    content = item["content"].strip()
    if not (10 <= len(question) <= 320):
        return None, "question-length"
    if not (10 <= len(content) <= 450):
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
        "branch": BRANCH[item["subject"]],
        "kind": "qa",
        "source": "gemini-generated",
        "tags": ["امتحان", item["grade"], item["form"]],
    }, "ok"


def generate_batch(client, model: str, n: int, subject: str | None, topic: str | None = None) -> list:
    import re

    prompt = PROMPT.format(n=n, grades="، ".join(GRADES), forms="، ".join(FORMS))
    if subject:
        prompt += f"\nركز هذه الدفعة على مادة: {subject}."
    if topic:
        prompt += f"\nتركيز إجباري لهذه الدفعة: {topic}."
    response = client.models.generate_content(model=model, contents=prompt)
    text = response.text or ""
    items = []
    for line in text.splitlines():
        line = re.sub(r"^```(?:json)?|```$", "", line.strip()).strip()
        if not line.startswith("{"):
            continue
        try:
            items.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return items


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=int, default=3000,
                        help="total validated questions wanted in the bank")
    parser.add_argument("--limit", type=int, default=None,
                        help="stop after N NEW questions this run (pilot)")
    parser.add_argument("--batch", type=int, default=10,
                        help="questions requested per model call")
    parser.add_argument("--subject", choices=SUBJECTS, default=None)
    parser.add_argument("--topic", default=None,
                        help="extra focus instruction for this run (e.g. 'الممنوع من الصرف')")
    parser.add_argument("--quota-nahw", type=int, default=2000)
    parser.add_argument("--quota-balagha", type=int, default=500)
    parser.add_argument("--quota-nusus", type=int, default=500)
    parser.add_argument("--out", default=str(OUT))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    seen = load_seen(out)
    log(f"Bank: {out} | existing: {len(seen)} | target: {args.target}")

    if args.dry_run:
        log("Dry run: nothing generated.")
        return 0

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        log("ERROR: GEMINI_API_KEY is not set (.env).")
        return 2
    from google import genai

    client = genai.Client(api_key=api_key)
    model = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")

    new_count = 0
    rejects: dict[str, int] = {}
    started = time.perf_counter()
    quotas = {"نحو": args.quota_nahw, "بلاغة": args.quota_balagha, "نصوص": args.quota_nusus}
    # Count what the existing bank already holds per subject (by branch).
    counts = dict.fromkeys(quotas, 0)
    if out.exists():
        with open(out, encoding="utf-8") as f:
            for line in f:
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    continue
                for subject, branch in BRANCH.items():
                    if item.get("branch") == branch:
                        counts[subject] += 1
    while (new_count < args.limit) if args.limit is not None else (len(seen) < args.target):
        if args.subject:
            subject = args.subject
        else:
            remaining = {s: quotas[s] - counts[s] for s in quotas if quotas[s] - counts[s] > 0}
            if not remaining:
                break
            subject = max(remaining, key=lambda s: remaining[s])
        try:
            candidates = generate_batch(client, model, args.batch, subject, args.topic)
        except Exception as exc:  # network/quota: back off and retry
            log(f"  generation error: {type(exc).__name__}: {exc} (retrying in 20s)")
            time.sleep(20)
            continue
        with open(out, "a", encoding="utf-8") as f:
            for candidate in candidates:
                memory, reason = validate(candidate, seen)
                rejects[reason] = rejects.get(reason, 0) + 1
                if memory is None:
                    continue
                f.write(json.dumps(memory, ensure_ascii=False) + "\n")
                f.flush()
                new_count += 1
                for name, branch in BRANCH.items():
                    if memory["branch"] == branch:
                        counts[name] += 1
                if args.limit is not None and new_count >= args.limit:
                    break
        elapsed = time.perf_counter() - started
        log(f"  +{new_count} new | total {len(seen)} | {elapsed:.0f}s | counts {counts} | rejects {rejects}")

    log(f"DONE: {new_count} new questions this run, {len(seen)} total in {out}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
