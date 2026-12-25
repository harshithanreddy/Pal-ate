"""Validate and import pasted labels.  python -m pwvop.import_labels FILE|- --model NAME [--hand]"""
import argparse, csv, datetime as dt, sys
from . import config, labels


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file", help="file of pasted labels, or - for stdin")
    ap.add_argument("--model", required=True, help="model name used (or 'human' with --hand)")
    ap.add_argument("--hand", action="store_true", help="write to hand_labels.csv for validation")
    a = ap.parse_args()
    text = sys.stdin.read() if a.file == "-" else open(a.file, encoding="utf-8-sig").read()

    with open(config.pub() / "reviews_meta.csv", newline="", encoding="utf-8") as f:
        known = {r["id"] for r in csv.DictReader(f)}
    target = config.pub() / ("hand_labels.csv" if a.hand else "labels.csv")
    existing = labels.read_labels(target)
    valid, rejects = labels.parse_label_text(text, known)
    fresh = []
    for row in valid:
        if row[0] in existing:
            rejects.append((list(row), "already labelled"))
        else:
            fresh.append(row)
    labels.append_labels(target, fresh, a.model, dt.date.today().isoformat())
    print(f"imported {len(fresh)}, rejected {len(rejects)} -> {target.name}")
    if rejects:
        with open(config.priv() / "rejects.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            for row, why in rejects: w.writerow([*row, why])
        print("rejected rows (fix and re-paste only these):")
        for row, why in rejects[:20]: print("  ", row[:1], why)


if __name__ == "__main__":
    main()