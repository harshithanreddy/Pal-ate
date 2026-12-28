"""Static PNG charts for the memo.  python -m pwvop.charts  ->  docs/figures/*.png
Bars are shares with 95% Wilson intervals. Titles state n so every chart stands alone."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mt
import numpy as np
import pandas as pd
from . import analyze, config

COL = {"en": "#2b6cb0", "ja": "#c05621", "zh": "#2f855a"}
BCOL = {"<20h": "#9ecae1", "20-100h": "#4292c6", ">100h": "#08519c"}
LABEL = {t: t.replace("_", " ") for t in config.TOPICS}


def _pct(ax, axis="y"):
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(mt.PercentFormatter(1.0, decimals=0))


def _grouped(ax, s, groups, colors, labels, topics):
    x = np.arange(len(topics)); w = 0.8 / len(groups)
    for i, g in enumerate(groups):
        sub = s[s["group"] == g].set_index("topic").reindex(topics)
        y = sub["share"].values
        pos = x + (i - (len(groups) - 1) / 2) * w
        ax.bar(pos, y, w, color=colors[g], label=labels[g])
        ax.errorbar(pos, y, yerr=[np.clip(y - sub["lo"].values, 0, None), np.clip(sub["hi"].values - y, 0, None)], fmt="none",
                    ecolor="#222", capsize=2, lw=0.9)
    ax.set_xticks(x); ax.set_xticklabels([LABEL[t] for t in topics], rotation=30, ha="right")
    _pct(ax); ax.spines[["top", "right"]].set_visible(False); ax.legend(frameon=False)


def _save(fig, name, outdir):
    fig.tight_layout(); fig.savefig(outdir / name, dpi=180); plt.close(fig)


def _by_lang(s, df):
    n = df.groupby("group").size()
    return {g: f"{config.GROUP_NAMES[g]} (n={n[g]})" for g in config.GROUPS if g in n}


def main():
    df = analyze.load()
    out = config.ROOT / "docs" / "figures"; out.mkdir(parents=True, exist_ok=True)
    groups = [g for g in config.GROUPS if g in set(df["group"])]

    # 1. complaint shares, all reviews
    s = analyze.share(df)
    order = s.groupby("topic")["k"].sum().sort_values(ascending=False).index.tolist()
    fig, ax = plt.subplots(figsize=(9, 4.6))
    _grouped(ax, s, groups, COL, _by_lang(s, df), order)
    ax.set_title("Share of reviews raising each complaint topic (any mention)\nAI-labelled; JA/ZH not independently validated", fontsize=10)
    _save(fig, "fig1_complaints_all.png", out)

    # 2. negative + mixed only
    nm = df[df["sentiment"] != "positive"]
    s2 = analyze.share(nm)
    fig, ax = plt.subplots(figsize=(9, 4.6))
    _grouped(ax, s2, groups, COL, _by_lang(s2, nm), order)
    ax.set_title("Complaint topics among negative and mixed reviews only (complaint is a main point)\nSmall n: read as direction, not precise values", fontsize=10)
    _save(fig, "fig2_complaints_negmix.png", out)

    # 3. friction in thumbs-up reviews
    ft = analyze.friction_table(df).sort_values("share")
    fig, ax = plt.subplots(figsize=(7, 4.2))
    y = np.arange(len(ft))
    ax.barh(y, ft["share"], color="#4a5568")
    ax.errorbar(ft["share"], y, xerr=[np.clip(ft["share"] - ft["lo"], 0, None), np.clip(ft["hi"] - ft["share"], 0, None)], fmt="none", ecolor="#111", capsize=2, lw=0.9)
    ax.set_yticks(y); ax.set_yticklabels([LABEL[t] for t in ft["topic"]]); _pct(ax, "x")
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_title(f"Friction that appears even in thumbs-up reviews (n={int(ft['n_thumbs_up'].iloc[0])})", fontsize=10)
    _save(fig, "fig3_friction_thumbs_up.png", out)

    # 4. playtime: top complaint topics by bucket
    p = analyze.playtime_share(df)
    top = order[:4]
    nb = df.groupby("playtime_bucket", observed=True).size()
    bl = {b: f"{b} (n={nb[b]})" for b in config.BUCKETS}
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    _grouped(ax, p, list(config.BUCKETS), BCOL, bl, top)
    ax.set_title("Top complaint topics by playtime at review (descriptive)\n<20h bucket is small", fontsize=10)
    _save(fig, "fig4_playtime.png", out)

    # 5. sentiment mix + collection windows
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 3.2))
    mix = pd.crosstab(df["group"], df["sentiment"], normalize="index").reindex(groups)
    left = np.zeros(len(groups))
    for sent, c in (("positive", "#38a169"), ("mixed", "#d69e2e"), ("negative", "#e53e3e")):
        v = mix[sent].values if sent in mix else np.zeros(len(groups))
        a1.barh([config.GROUP_NAMES[g] for g in groups], v, left=left, color=c, label=sent); left += v
    a1.xaxis.set_major_formatter(mt.PercentFormatter(1.0, decimals=0)); a1.legend(frameon=False, ncol=3, loc="lower center", bbox_to_anchor=(0.5, 1.0))
    a1.spines[["top", "right"]].set_visible(False); a1.set_title("Sentiment by language", fontsize=10, pad=24)
    d = pd.to_datetime(df["timestamp"], unit="s")
    for i, g in enumerate(groups):
        t = d[df["group"] == g]
        a2.barh(i, (t.max() - t.min()).total_seconds() / 86400 + 0.5, left=mdates(t.min()), color=COL[g])
    a2.set_yticks(range(len(groups))); a2.set_yticklabels([config.GROUP_NAMES[g] for g in groups])
    a2.xaxis_date(); a2.spines[["top", "right"]].set_visible(False)
    a2.set_title("Time window each sample covers (newest ~200 per language)", fontsize=10)
    a2.tick_params(axis="x", rotation=30); _save(fig, "fig5_sentiment_and_windows.png", out)
    audit = config.pub() / "validation_complaint_audit.csv"
    n_fig = 5
    if audit.exists():
        ca = pd.read_csv(audit); ca = ca[(ca["reference"] == "corrected") & ca["topic"].isin(config.COMPLAINT_TOPICS)]
        ca = ca.assign(hand=ca["tp"] + ca["fn_in_tagged"] + ca["fn_untagged_est"]).set_index("topic")
        top = [t for t in ("grind", "content_depth", "controls_ui", "base_automation", "pal_ai", "crashes_bugs", "balance") if t in ca.index]
        NICE = {"grind": "Grind", "content_depth": "Endgame\ncontent", "controls_ui": "Controls\n/ UI", "base_automation": "Base\nautomation",
                "pal_ai": "Pal\nbehaviour", "crashes_bugs": "Crashes\n/ bugs", "balance": "Balance"}
        fig, ax = plt.subplots(figsize=(8, 3.9))
        for k, (col, lab, color) in enumerate((("ai_tags", "AI complaint tags", "#c0561e"), ("hand", "Hand-checked estimate", "#2a6bb0"))):
            for j, t in enumerate(top):
                v = ca.loc[t, col]; x = j + (k - .5) * .36
                ax.bar(x, v, .36, color=color, label=lab if j == 0 else None)
                ax.text(x, v + .3, f"{v:.0f}" if v == round(v) else f"~{v:.0f}", ha="center", fontsize=9)
        ax.set_xticks(range(len(top))); ax.set_xticklabels([NICE[t] for t in top], fontsize=9); ax.set_ylim(0, 21)
        ax.yaxis.set_major_locator(mt.MaxNLocator(integer=True)); ax.set_ylabel("English reviews raising the topic"); ax.set_title("English: complaint tags by the AI vs the hand reading", loc="left", fontsize=11, fontweight="bold")
        ax.spines[["top", "right"]].set_visible(False); ax.legend(frameon=False)
        _save(fig, "fig6_ai_vs_hand.png", out); n_fig = 6
    print(f"saved {n_fig} figures to {out}")


def mdates(ts):
    import matplotlib.dates as md
    return md.date2num(ts)


if __name__ == "__main__":
    main()