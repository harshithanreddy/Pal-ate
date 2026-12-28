"""Print and save the main results.  python -m pwvop.report
Writes CSVs to data/public/results/. Complaint shares are reported two ways:
  all    = any mention, any intensity (lenient AI threshold)
  negmix = only negative/mixed reviews, where a complaint is a main point
"""
import pandas as pd
from . import analyze, config, labels, validate


def _fmt(r):
    return f"{int(r.k)}/{int(r.n)} {r.share:.0%} ({r.lo:.0%}-{r.hi:.0%})"


def _pivot(s):
    if s.empty:
        return pd.DataFrame({"note": ["no reviews in this view"]})
    s = s.copy()
    s["cell"] = s.apply(_fmt, axis=1)
    return s.pivot(index="topic", columns="group", values="cell").reindex(config.COMPLAINT_TOPICS)


def main():
    df = analyze.load()
    out = config.pub() / "results"; out.mkdir(exist_ok=True)
    print("== Reviews per group (after exclusions) ==")
    print(df.groupby("group").size().to_string())
    print("\n== Sentiment by group ==")
    print(pd.crosstab(df["group"], df["sentiment"]).to_string())
    print("\n== Thumbs (voted_up) vs sentiment ==")
    print(pd.crosstab(df["voted_up"], df["sentiment"]).to_string())

    s_all = analyze.share(df)
    nm = df[df["sentiment"] != "positive"]
    s_nm = analyze.share(nm) if len(nm) else pd.DataFrame(columns=s_all.columns)
    s_all.to_csv(out / "topic_share_all.csv", index=False)
    s_nm.to_csv(out / "topic_share_negmix.csv", index=False)
    print("\n== Complaint topics, ALL reviews: k/n share (95% Wilson) ==")
    print(_pivot(s_all).to_string())
    print(f"\n== Complaint topics, NEGATIVE+MIXED only (n per group: {nm.groupby('group').size().to_dict()}) ==")
    print(_pivot(s_nm).to_string())

    ctx = analyze.share(df, topics=config.CONTEXT_TOPICS)
    ctx.to_csv(out / "context_topics_mentions.csv", index=False)
    print("\n== Context topics: MENTIONS, not necessarily complaints (often praise of price / views on the lawsuit) ==")
    print(ctx.assign(cell=ctx.apply(_fmt, axis=1)).pivot(index="topic", columns="group", values="cell").to_string())

    for name, s in (("all", s_all), ("negmix", s_nm)):
        sig = analyze.significant_pairs(s)
        sig.to_csv(out / f"significant_pairs_{name}.csv", index=False)
        print(f"\n== Language differences with non-overlapping intervals ({name}) ==")
        print(sig.round(3).to_string(index=False) if len(sig) else "none")

    ft = analyze.friction_table(df)
    ft.to_csv(out / "friction_table.csv", index=False)
    print("\n== Friction: complaint topics in thumbs-up reviews ==")
    print(ft.round(3).to_string(index=False))

    pt = analyze.playtime_share(df)
    pt.to_csv(out / "playtime_share.csv", index=False)
    print("\n== Playtime buckets, ALL reviews ==")
    print(df.groupby("playtime_bucket", observed=True).size().to_string())
    print(_pivot(pt).reindex(columns=list(config.BUCKETS)).to_string())
    audit = config.pub() / "audit_findings.csv"
    if audit.exists():
        xc = analyze.crosscheck(df, audit)
        xc.to_csv(out / "audit_crosscheck.csv", index=False)
        print("\n== Cross-check with the Pal Balance Audit (reviews mentioning the mapped topic) ==")
        print(xc.assign(cell=xc.apply(_fmt, axis=1))[["finding", "topics", "cell"]].to_string(index=False))

    hand = config.pub() / "hand_labels.csv"
    if hand.exists():
        first = labels.read_labels(hand)
        corrected = validate.adjudicated_reference(first, validate.read_reread(first))
        mood = validate.mood_agreement(labels.read_labels(config.pub() / "labels.csv"), corrected,
                                       validate.read_design(), exclude=analyze.load_exclusions()["id"])
        mood.to_csv(out / "mood_agreement.csv", index=False)
        print("\n== Mood: AI against the hand reading (with rereads), English ==")
        print(mood.round(3).to_string(index=False))

    print(f"\nCSVs saved to {out}")


if __name__ == "__main__":
    main()