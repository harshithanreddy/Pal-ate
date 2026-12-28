"""Blind hand-label validation.
  python -m pwvop.validate sample [--n 60] [--seed 7]   -> private/validation_blank.csv (no model labels shown)
  python -m pwvop.import_labels FILE --model human --hand
  python -m pwvop.validate score                          -> accuracy/precision/recall with Wilson CIs
"""
import argparse, csv, json, random
import pandas as pd
from . import config, labels
from .analyze import load_exclusions
from .stats import wilson


def make_sample(n, seed, groups=None):
    excluded = set(load_exclusions()["id"])
    labelled = [i for i in labels.read_labels(config.pub() / "labels.csv") if i not in excluded]
    raw = {}
    for l in open(config.priv() / "raw_reviews.jsonl", encoding="utf-8"):
        r = json.loads(l); raw[r["id"]] = r
    rng = random.Random(seed)
    picked = []
    for g in (groups or config.GROUPS):
        ids = [i for i in labelled if i.startswith(g + "_")]
        picked += rng.sample(ids, min(n, len(ids)))
    p = config.priv() / "validation_blank.csv"
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["id", "text", "sentiment", "topics"])
        for i in picked: w.writerow([i, raw[i]["text"][:1500], "", ""])
    return p, len(picked)


def score(model_labels, hand_labels, exclude=()):
    rows = []
    hand_labels = {i: v for i, v in hand_labels.items() if i not in set(exclude)}
    groups = sorted({i.split("_")[0] for i in hand_labels})
    for g in groups:
        ids = [i for i in hand_labels if i.startswith(g + "_") and i in model_labels]
        n = len(ids)
        if not n: continue
        agree = sum(model_labels[i]["sentiment"] == hand_labels[i]["sentiment"] for i in ids)
        tp = fp = fn = 0
        for i in ids:
            m = set(model_labels[i]["topics"].split("|")); h = set(hand_labels[i]["topics"].split("|"))
            tp += len(m & h); fp += len(m - h); fn += len(h - m)
        def fmt(k, d):
            lo, hi = wilson(k, d); return (k / d if d else float("nan"), lo, hi)
        s, p, r = fmt(agree, n), fmt(tp, tp + fp), fmt(tp, tp + fn)
        rows.append({"group": g, "n_reviews": n,
                     "sentiment_acc": s[0], "sent_lo": s[1], "sent_hi": s[2],
                     "topic_precision": p[0], "prec_lo": p[1], "prec_hi": p[2],
                     "topic_recall": r[0], "rec_lo": r[1], "rec_hi": r[2]})
    return pd.DataFrame(rows)


def score_by_topic(model_labels, hand_labels, exclude=()):
    """Per-topic tp/fp/fn with precision and recall (counts are small; read them as counts)."""
    ex = set(exclude)
    ids = [i for i in hand_labels if i in model_labels and i not in ex]
    rows = []
    for t in config.TOPICS:
        tp = fp = fn = 0
        for i in ids:
            m = t in model_labels[i]["topics"].split("|")
            h = t in hand_labels[i]["topics"].split("|")
            tp += m and h; fp += m and not h; fn += h and not m
        rows.append({"topic": t, "complaint": t in config.COMPLAINT_TOPICS, "tp": tp, "fp": fp, "fn": fn,
                     "precision": tp / (tp + fp) if tp + fp else float("nan"),
                     "recall": tp / (tp + fn) if tp + fn else float("nan")})
    return pd.DataFrame(rows)


def disagreements(model_labels, hand_labels, exclude=()):
    ex = set(exclude)
    out = []
    for i, h in hand_labels.items():
        m = model_labels.get(i)
        if not m or i in ex:
            continue
        if m["sentiment"] != h["sentiment"] or set(m["topics"].split("|")) != set(h["topics"].split("|")):
            out.append({"id": i, "model_sentiment": m["sentiment"], "hand_sentiment": h["sentiment"],
                        "model_topics": m["topics"], "hand_topics": h["topics"]})
    return pd.DataFrame(out)



DESIGN = "validation_design.csv"


def read_design():
    p = config.pub() / DESIGN
    if not p.exists():
        return {}
    with open(p, newline="", encoding="utf-8-sig") as f:
        return {r["id"]: r["draw"] for r in csv.DictReader(f)}


def make_topup(n_b, seed, group="en"):
    """Census of every English review with an AI complaint tag, plus a random sample of the untagged ones.
    Writes a shuffled blind sheet (id, text, empty labels) and records how each hand-labelled review was drawn."""
    model = labels.read_labels(config.pub() / "labels.csv")
    hand = labels.read_labels(config.pub() / "hand_labels.csv")
    ex = set(load_exclusions()["id"])
    design = read_design()
    if any(v.startswith("topup") for v in design.values()):
        raise SystemExit("A top-up was already drawn (validation_design.csv). Import its labels, or delete the file to redo.")
    for i in hand:
        design.setdefault(i, "random")
    C = set(config.COMPLAINT_TOPICS)
    pop = [i for i in model if i.startswith(group + "_") and i not in ex]
    tagged = lambda i: bool(set(model[i]["topics"].split("|")) & C)
    a_new = [i for i in pop if tagged(i) and i not in hand]
    b_pool = [i for i in pop if not tagged(i) and i not in hand]
    rng = random.Random(seed)
    b_new = rng.sample(b_pool, min(n_b, len(b_pool)))
    picked = a_new + b_new
    rng.shuffle(picked)
    raw = {}
    for l in open(config.priv() / "raw_reviews.jsonl", encoding="utf-8"):
        r = json.loads(l); raw[r["id"]] = r
    sheet = config.priv() / "validation_topup_blank.csv"
    with open(sheet, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["id", "text", "sentiment", "topics"])
        for i in picked:
            w.writerow([i, raw[i]["text"][:1500], "", ""])
    for i in a_new: design[i] = "topup_census"
    for i in b_new: design[i] = "topup_random"
    with open(config.pub() / DESIGN, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["id", "draw"])
        for i, d in sorted(design.items()): w.writerow([i, d])
    return sheet, len(a_new), len(b_new)


def complaint_audit(model, hand, exclude=(), group="en", n_boot=5000, seed=11):
    """Precision/recall of the AI's COMPLAINT tags in one language.
    Stratum A = reviews where the AI tagged a complaint: every one must be hand-labelled (census), so precision is exact.
    Stratum B = reviews with no AI complaint tag: hand-labelled ones are a simple random sample, scaled up to estimate misses.
    Recall = tp / (tp + misses inside A + estimated misses inside B); bootstrap interval resamples B."""
    C = set(config.COMPLAINT_TOPICS)
    ex = set(exclude)
    ctags = lambda r: set(r["topics"].split("|")) & C
    pop = [i for i in model if i.startswith(group + "_") and i not in ex]
    A = [i for i in pop if ctags(model[i])]
    B = [i for i in pop if not ctags(model[i])]
    a_missing = [i for i in A if i not in hand]
    bs = [i for i in B if i in hand]
    if not bs:
        raise ValueError("no hand-labelled reviews without AI complaint tags")
    rng = random.Random(seed)
    rows = []
    for name, T in [("ALL complaint topics", C)] + [(t, {t}) for t in config.COMPLAINT_TOPICS]:
        tp = fp = fn_a = 0
        for i in A:
            if i not in hand:
                continue
            m, h = ctags(model[i]) & T, ctags(hand[i]) & T
            tp += len(m & h); fp += len(m - h); fn_a += len(h - m)
        per_b = [len(ctags(hand[i]) & T) for i in bs]
        if tp + fp + fn_a + sum(per_b) == 0:
            continue
        est = sum(per_b) * len(B) / len(bs)
        denom = tp + fn_a + est
        rec = tp / denom if denom > 0 else float("nan")
        boots = []
        for _ in range(n_boot):
            e = sum(rng.choice(per_b) for _ in per_b) * len(B) / len(bs)
            d = tp + fn_a + e
            if d > 0:
                boots.append(tp / d)
        boots.sort()
        lo, hi = (boots[int(0.025 * len(boots))], boots[min(int(0.975 * len(boots)), len(boots) - 1)]) if boots else (float("nan"),) * 2
        plo, phi = wilson(tp, tp + fp) if tp + fp else (float("nan"),) * 2
        rows.append({"topic": name, "ai_tags": tp + fp, "tp": tp, "fp": fp, "fn_in_tagged": fn_a,
                     "fn_untagged_seen": sum(per_b), "fn_untagged_est": round(est, 1),
                     "precision": tp / (tp + fp) if tp + fp else float("nan"), "prec_lo": plo, "prec_hi": phi,
                     "recall": rec, "rec_lo": lo, "rec_hi": hi})
    df = pd.DataFrame(rows)
    df.attrs.update({"a_reviews": len(A), "b_reviews": len(B), "b_labelled": len(bs), "a_missing": a_missing})
    return df


def mood_agreement(model, hand, design, exclude=(), group="en"):
    """How often the AI and the hand reading give the same sentiment, by how the review was drawn.
    Most reviews are positive, so the random sample is shown next to always answering "positive"."""
    C = set(config.COMPLAINT_TOPICS)
    ex = set(exclude)
    pop = [i for i in model if i.startswith(group + "_") and i not in ex]
    tagged = {i for i in pop if set(model[i]["topics"].split("|")) & C}
    read = [i for i in pop if i in hand]
    same = lambda i: model[i]["sentiment"] == hand[i]["sentiment"]
    rnd = [i for i in read if design.get(i, "random") == "random"]
    a, b = [i for i in read if i in tagged], [i for i in read if i not in tagged]
    unhappy = [i for i in read if model[i]["sentiment"] != "positive"]
    rows = [("random sample: AI and hand agree", sum(map(same, rnd)), len(rnd)),
            ("random sample: always answering positive", sum(hand[i]["sentiment"] == "positive" for i in rnd), len(rnd)),
            ("reviews with an AI complaint tag: AI and hand agree", sum(map(same, a)), len(a)),
            ("AI says mixed or negative: hand says so too", sum(hand[i]["sentiment"] != "positive" for i in unhappy), len(unhappy))]
    df = pd.DataFrame([{"measure": m, "k": k, "n": n, "share": k / n if n else float("nan")} for m, k, n in rows])
    if a and b:
        est = sum(map(same, a)) / len(a) * len(tagged) + sum(map(same, b)) / len(b) * (len(pop) - len(tagged))
        df.loc[len(df)] = ["all reviews: estimated agreement", round(est, 1), len(pop), est / len(pop)]
    return df


def read_reread(known_ids):
    """Labels from the second look at reviews whose first hand label was in doubt (id, sentiment, topics, reason).
    The first, blind labels stay untouched in hand_labels.csv. A reread is not blind."""
    rows = labels.read_labels(config.pub() / "hand_reread.csv")
    lines = "\n".join(f"{i},{r['sentiment']},{r['topics']}" for i, r in rows.items())
    _, bad = labels.parse_label_text(lines, set(known_ids))
    if bad:
        raise SystemExit(f"hand_reread.csv has invalid rows: {bad[:5]}")
    return rows


def adjudicated_reference(hand, adj):
    """Overlay adjudicated or reread labels on the original blind hand labels (original stays untouched)."""
    out = dict(hand)
    for i, r in adj.items():
        if i in hand:
            out[i] = {"sentiment": r["sentiment"], "topics": r["topics"]}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["sample", "topup", "score"])
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--n-b", type=int, default=40, help="topup: random reviews without AI complaint tags")
    ap.add_argument("--groups", nargs="+", choices=list(config.GROUPS), help="e.g. --groups en")
    a = ap.parse_args()
    if a.cmd == "topup":
        sheet, na, nb = make_topup(a.n_b, a.seed if a.seed != 7 else 11)
        print(f"{na} reviews with an AI complaint tag (all of them) + {nb} random untagged = {na + nb} -> {sheet}")
        print("Hand-label WITHOUT looking at model labels, then: python -m pwvop.import_labels FILE --model human --hand")
    elif a.cmd == "sample":
        p, k = make_sample(a.n, a.seed, a.groups)
        print(f"{k} reviews -> {p}. Hand-label WITHOUT looking at model labels.")
    else:
        model = labels.read_labels(config.pub() / "labels.csv")
        hand_all = labels.read_labels(config.pub() / "hand_labels.csv")
        corrected = adjudicated_reference(hand_all, read_reread(hand_all))
        design = read_design()
        # headline scores use only the original random sample; top-up reviews are not a random sample
        hand = {i: v for i, v in hand_all.items() if design.get(i, "random") == "random"}
        ex = set(load_exclusions()["id"])
        refs = {"blind": hand}
        adj_path = config.pub() / "hand_adjudication.csv"
        if adj_path.exists():
            adj = labels.read_labels(adj_path)
            lines = "\n".join(f"{i},{r['sentiment']},{r['topics']}" for i, r in adj.items())
            _, bad = labels.parse_label_text(lines, set(hand))
            if bad:
                raise SystemExit(f"hand_adjudication.csv has invalid rows: {bad[:5]}")
            refs["adjudicated"] = adjudicated_reference(hand, adj)
            refs_all_adj = adjudicated_reference(corrected, adj)
        else:
            refs_all_adj = None
        frames, tframes = [], []
        for name, ref in refs.items():
            d = score(model, ref, exclude=ex); d.insert(0, "reference", name); frames.append(d)
            b = score_by_topic(model, ref, exclude=ex); b.insert(0, "reference", name); tframes.append(b)
            print(f"\n== Reference: {name} ==")
            print(d.drop(columns="reference").round(3).to_string(index=False))
            print("Per topic (tp = both tagged, fp = model only, fn = human only):")
            print(b.drop(columns=["reference", "complaint"]).round(2).to_string(index=False))
        pd.concat(frames).to_csv(config.pub() / "validation_scores.csv", index=False)
        pd.concat(tframes).to_csv(config.pub() / "validation_by_topic.csv", index=False)
        if any(v.startswith("topup") for v in design.values()):
            caf = []
            for name, ref in (("blind", hand_all), ("corrected", corrected), ("adjudicated", refs_all_adj)):
                if ref is None:
                    continue
                ca = complaint_audit(model, ref, exclude=ex)
                miss = ca.attrs["a_missing"]
                if miss:
                    print(f"WARNING: {len(miss)} AI-tagged reviews are not hand-labelled yet, so precision is incomplete: {miss[:5]}")
                ca.insert(0, "reference", name); caf.append(ca)
                print(f"\n== Complaint-tag audit, English ({name}): {ca.attrs['a_reviews']} AI-tagged reviews checked, "
                      f"{ca.attrs['b_labelled']} of {ca.attrs['b_reviews']} untagged reviews sampled ==")
                print(ca.drop(columns="reference").round(2).to_string(index=False))
            pd.concat(caf).to_csv(config.pub() / "validation_complaint_audit.csv", index=False)
        d = disagreements(model, hand_all, exclude=ex)
        d.to_csv(config.priv() / "disagreements.csv", index=False)
        print(f"\n{len(d)} reviews differ (blind) -> data/private/disagreements.csv")


if __name__ == "__main__":
    main()