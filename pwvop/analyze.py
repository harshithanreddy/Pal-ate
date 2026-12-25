import pandas as pd
from . import config
from .stats import wilson


def load_exclusions():
    """Reviews excluded after labelling (non-reviews, wrong language). Committed and documented."""
    p = config.pub() / "exclusions.csv"
    if not p.exists():
        return pd.DataFrame(columns=["id", "reason"])
    return pd.read_csv(p)


def load(apply_exclusions=True):
    meta = pd.read_csv(config.pub() / "reviews_meta.csv")
    lab = pd.read_csv(config.pub() / "labels.csv")
    df = meta.merge(lab[["id", "sentiment", "topics"]], on="id", how="inner")
    if apply_exclusions:
        df = df[~df["id"].isin(load_exclusions()["id"])].reset_index(drop=True)
    df["topic_list"] = df["topics"].fillna("").str.split("|")
    df["playtime_bucket"] = pd.Categorical(
        df["playtime_h"].map(config.bucket), categories=config.BUCKETS, ordered=True)
    return df


def share(df, by="group", topics=config.COMPLAINT_TOPICS):
    rows = []
    for g, sub in df.groupby(by, observed=True):
        n = len(sub)
        for t in topics:
            k = int(sub["topic_list"].map(lambda l: t in l).sum())
            lo, hi = wilson(k, n)
            rows.append({"group": g, "topic": t, "k": k, "n": n,
                         "share": k / n if n else 0.0, "lo": lo, "hi": hi})
    return pd.DataFrame(rows)


def significant_pairs(s):
    """Only report differences whose Wilson intervals do not overlap."""
    out = []
    for t, sub in s.groupby("topic"):
        r = sub.to_dict("records")
        for i in range(len(r)):
            for j in range(i + 1, len(r)):
                a, b = r[i], r[j]
                if a["lo"] > b["hi"] or b["lo"] > a["hi"]:
                    out.append({"topic": t, "a": a["group"], "b": b["group"],
                                "share_a": a["share"], "share_b": b["share"]})
    return pd.DataFrame(out, columns=["topic", "a", "b", "share_a", "share_b"])


def friction_table(df):
    """Complaint topics appearing in thumbs-up reviews."""
    pos = df[df["voted_up"] == 1]
    n = len(pos)
    rows = []
    for t in config.COMPLAINT_TOPICS:
        k = int(pos["topic_list"].map(lambda l: t in l).sum())
        lo, hi = wilson(k, n)
        row = {"topic": t, "k": k, "n_thumbs_up": n, "share": k / n if n else 0.0, "lo": lo, "hi": hi}
        for g in config.GROUPS:
            row[f"k_{g}"] = int(pos[pos["group"] == g]["topic_list"].map(lambda l: t in l).sum())
        rows.append(row)
    return pd.DataFrame(rows).sort_values("k", ascending=False).reset_index(drop=True)


def playtime_share(df):
    return share(df, by="playtime_bucket")


def crosscheck(df, path):
    """Descriptive: for each audit finding, how many reviews mention the mapped topics.
    CSV columns: finding,topics (pipe-separated),note"""
    m = pd.read_csv(path)
    rows = []
    for _, f in m.iterrows():
        ts = str(f["topics"]).split("|")
        hit = df["topic_list"].map(lambda l: any(t in l for t in ts))
        k, n = int(hit.sum()), len(df)
        lo, hi = wilson(k, n)
        rows.append({"finding": f["finding"], "topics": f["topics"], "k": k, "n": n,
                     "share": k / n if n else 0.0, "lo": lo, "hi": hi,
                     "note": f.get("note", "")})
    return pd.DataFrame(rows)