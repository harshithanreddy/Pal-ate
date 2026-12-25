"""Rewrite data/public/labels.csv cleanly: UTF-8 (no BOM), 5 columns, every row validated.

  python scripts/normalize_labels.py --model "<model name you used>"

Keeps a backup in data/private/labels.csv.bak. Fills model/labelled_on only where missing.
"""
import argparse, csv, datetime as dt, shutil, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pwvop import config, labels


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--date", default=dt.date.today().isoformat())
    a = ap.parse_args()
    path = config.pub() / "labels.csv"
    shutil.copy(path, config.priv() / "labels.csv.bak")

    known = {r["id"] for r in csv.DictReader(open(config.pub() / "reviews_meta.csv", encoding="utf-8-sig"))}
    out, rejects, seen = [], [], set()
    for row in csv.reader(open(path, encoding="utf-8-sig", newline="")):
        row = [c.strip() for c in row]
        if not row or row[0].lower() == "id":
            continue
        ok, bad = labels.parse_label_text(",".join(row[:3]), known)
        if bad or row[0] in seen:
            rejects.append((row, bad[0][1] if bad else "duplicate id")); continue
        seen.add(row[0])
        model = row[3] if len(row) > 3 and row[3] else a.model
        date = row[4] if len(row) > 4 and row[4] else a.date
        rid, sent, tl = ok[0]
        out.append([rid, sent, "|".join(tl), model, date])

    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(labels.COLS); w.writerows(out)
    print(f"wrote {len(out)} rows, rejected {len(rejects)}; backup in data/private/labels.csv.bak")
    for row, why in rejects: print("  rejected:", row[:3], why)
    missing = sorted(known - seen)
    print("reviews with no label:", missing)


if __name__ == "__main__":
    main()