"""Label parsing/validation shared by model labels and hand labels."""
import csv
from . import config

COLS = ["id", "sentiment", "topics", "model", "labelled_on"]


def parse_label_text(text, known_ids):
    """Return (valid_rows, rejects). Each row is (id, sentiment, [topics])."""
    lines = [l for l in text.splitlines() if l.strip() and not l.strip().startswith("```")]
    valid, rejects, seen = [], [], set()
    for row in csv.reader(lines):
        row = [c.strip() for c in row]
        if row and row[0].lower() == "id":
            continue
        if len(row) != 3:
            rejects.append((row, "expected 3 columns: id,sentiment,topics")); continue
        rid, sent, topics = row
        sent = sent.lower()
        tl = [t.strip().lower() for t in topics.split("|") if t.strip()]
        reason = None
        if rid not in known_ids: reason = "unknown id"
        elif rid in seen: reason = "duplicate id in paste"
        elif sent not in config.SENTIMENTS: reason = f"bad sentiment '{sent}'"
        elif not 1 <= len(tl) <= 3: reason = "need 1 to 3 topics"
        elif len(set(tl)) != len(tl): reason = "repeated topic"
        else:
            bad = [t for t in tl if t not in config.TOPICS]
            if bad: reason = f"topic not in taxonomy: {bad}"
        if reason:
            rejects.append((row, reason)); continue
        seen.add(rid)
        valid.append((rid, sent, tl))
    return valid, rejects


def read_labels(path):
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


def append_labels(path, rows, model, date):
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(COLS)
        for rid, sent, tl in rows:
            w.writerow([rid, sent, "|".join(tl), model, date])
