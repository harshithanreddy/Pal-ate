"""Export unlabelled reviews as CSV batches (id,text only) for labelling in chat."""
import argparse, csv, json
from . import config, labels

PROMPT = """You are labelling Steam reviews of Palworld. For EACH row in the CSV below, output one line:
id,sentiment,topics
- sentiment: positive | negative | mixed (overall stance of the review, not just the thumb)
- topics: 1 to 3 values joined by | (pipe), from this fixed list ONLY:
  performance, crashes_bugs, multiplayer_servers, balance, content_depth, grind,
  base_automation, pal_ai, controls_ui, price_value, controversy, praise, other
- Tag a complaint topic only when the reviewer raises it as a problem or friction.
  Use `praise` when they like something. Use `other` if nothing fits.
- Reviews may be English, Japanese or Chinese. Judge slang and sarcasm by meaning.
- Output only CSV lines in a code block, no header, no commentary. Keep every id exactly as given.
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", type=int, default=100)
    a = ap.parse_args()
    out = config.priv() / "batches"; out.mkdir(exist_ok=True)
    for old in out.glob("batch_*.csv"): old.unlink()
    done = set(labels.read_labels(config.pub() / "labels.csv"))
    rows = [json.loads(l) for l in open(config.priv() / "raw_reviews.jsonl", encoding="utf-8")]
    todo = [r for r in rows if r["id"] not in done]
    for i in range(0, len(todo), a.size):
        p = out / f"batch_{i // a.size + 1:02d}.csv"
        with open(p, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(["id", "text"])
            for r in todo[i:i + a.size]:
                w.writerow([r["id"], r["text"][:1500]])
    (out / "LABELING_PROMPT.txt").write_text(PROMPT, encoding="utf-8")
    print(f"{len(todo)} unlabelled reviews -> {len(list(out.glob('batch_*.csv')))} batches in {out}")


if __name__ == "__main__":
    main()
