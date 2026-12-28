"""Dashboard for the Palworld Voice-of-Player Snapshot. Call render() from a Streamlit script."""
import json
import altair as alt
import pandas as pd
import streamlit as st
from . import analyze, config

LANG_ORDER = [config.GROUP_NAMES[g] for g in config.GROUPS]          # English, Japanese, Chinese
LANG_SCALE = alt.Scale(domain=LANG_ORDER, range=["#2b6cb0", "#c05621", "#2f855a"])
BUCKET_RANGE = ["#9ecae1", "#4292c6", "#08519c"]
ERR = "#9aa5b8"          # error bars: visible on both light and dark themes
LABEL = lambda t: t.replace("_", " ")
pct = lambda x: "–" if pd.isna(x) else f"{x:.0%}"


def _bars(s, topic_order, group_order, scale, legend):
    base = alt.Chart(s).encode(
        x=alt.X("topic:N", sort=topic_order, title=None, axis=alt.Axis(labelAngle=-30)),
        xOffset=alt.XOffset("group:N", sort=group_order))
    b = base.mark_bar().encode(
        y=alt.Y("share:Q", axis=alt.Axis(format="%", tickCount=6), title="Share of reviews"),
        color=alt.Color("group:N", title=legend, scale=scale, sort=group_order),
        tooltip=["group", "topic", "k", "n", alt.Tooltip("share:Q", format=".1%")])
    e = base.mark_rule(color=ERR, strokeWidth=1.6).encode(y="lo:Q", y2="hi:Q")
    return (b + e).properties(height=340)


def _prep(s):
    s = s.copy(); s["topic"] = s["topic"].map(LABEL); return s


def render():
    df = analyze.load()
    n_excl = len(analyze.load_exclusions())
    NAMES = config.GROUP_NAMES

    st.title("Palworld Voice-of-Player Snapshot")
    c = st.columns(4)
    c[0].metric("Labelled reviews", len(df))
    c[1].metric("Thumbs-up (reviews ≥20 chars)", f"{(df['voted_up'] == 1).mean():.0%}",
                help="Reviews under 20 characters were excluded. Short reviews are likely mostly positive, so this is probably below the platform-wide rate.")
    c[2].metric("Negative or mixed", int((df["sentiment"] != "positive").sum()))
    c[3].metric("Excluded after labelling", n_excl)

    st.warning(
        "**How the labels were made.** Every label was assigned by an AI model (Claude), not by a person. "
        "As a check, the author hand-labelled a random sample of 60 English reviews, blind to the AI labels "
        "(see the Validation tab). AI labelling is weakest on slang, sarcasm and jokes. "
        "The Japanese and Chinese groups are **not independently validated**: the author does not read "
        "either language and could not check them. Treat those shares as lower confidence.")
    st.caption("Snapshot of the newest Steam reviews, not a trend. Error bars are 95% Wilson intervals; "
               "differences inside them are not findings.")
    st.caption("Independent portfolio project using public Steam review data. Not affiliated with or endorsed by "
               "Valve, Steam or Pocketpair. Review text is not published.")

    tabs = st.tabs(["Overview", "Complaints", "Friction", "Playtime", "Validation", "Method & limits"])
    order_raw = analyze.share(df).groupby("topic")["k"].sum().sort_values(ascending=False).index.tolist()
    topic_order = [LABEL(t) for t in order_raw]

    with tabs[0]:
        st.subheader("Sentiment by language")
        mix = df.groupby(["group", "sentiment"]).size().reset_index(name="n")
        mix["Language"] = mix["group"].map(NAMES)
        st.altair_chart(alt.Chart(mix).mark_bar().encode(
            y=alt.Y("Language:N", sort=LANG_ORDER, title=None),
            x=alt.X("n:Q", stack="normalize", axis=alt.Axis(format="%", tickCount=5), title="Share"),
            color=alt.Color("sentiment:N", scale=alt.Scale(domain=["positive", "mixed", "negative"],
                                                          range=["#38a169", "#d69e2e", "#e53e3e"])),
            tooltip=["Language", "sentiment", "n"]).properties(height=160), width="stretch")
        st.subheader("Time window each sample covers")
        d = df.assign(date=pd.to_datetime(df["timestamp"], unit="s"), Language=df["group"].map(NAMES))
        win = d.groupby("Language")["date"].agg(["min", "max", "count"]).reset_index()
        st.altair_chart(alt.Chart(win).mark_bar(height=18).encode(
            y=alt.Y("Language:N", sort=LANG_ORDER, title=None),
            x=alt.X("min:T", title=None, axis=alt.Axis(format="%b %d", tickCount=8)), x2="max:T",
            color=alt.Color("Language:N", scale=LANG_SCALE, legend=None),
            tooltip=["Language", "min", "max", "count"]).properties(height=140), width="stretch")
        st.caption("Each sample is the newest ~200 usable reviews per language, so busier languages cover a "
                   "shorter window. A language comparison here is also a time-window comparison.")

    with tabs[1]:
        view = st.radio("Which reviews", ["Any mention (all reviews)",
                                          "Negative and mixed only (complaint is a main point)"], horizontal=True)
        sub = df if view.startswith("Any") else df[df["sentiment"] != "positive"]
        s = analyze.share(sub)
        sig = analyze.significant_pairs(s)
        s["group"] = s["group"].map(NAMES)
        st.altair_chart(_bars(_prep(s), topic_order, LANG_ORDER, LANG_SCALE, "Language"), width="stretch")
        st.caption("n: " + ", ".join(f"{NAMES[g]} {int((sub['group'] == g).sum())}" for g in config.GROUPS))
        if len(sig):
            st.write("Language differences whose intervals do not overlap (possible, not confirmed):")
            show = pd.DataFrame({
                "Topic": sig["topic"].map(LABEL), "Language A": sig["a"].map(NAMES), "Share A": sig["share_a"].map(pct),
                "Language B": sig["b"].map(NAMES), "Share B": sig["share_b"].map(pct)})
            st.dataframe(show, hide_index=True)
        else:
            st.write("No language differences clear the intervals in this view.")
        with st.expander("Context topics: mentions, not necessarily complaints"):
            ctx = analyze.share(df, topics=config.CONTEXT_TOPICS)
            st.dataframe(pd.DataFrame({
                "Topic": ctx["topic"].map(LABEL), "Language": ctx["group"].map(NAMES),
                "Reviews": ctx["k"].astype(str) + " / " + ctx["n"].astype(str),
                "Share (95% CI)": ctx.apply(lambda r: f"{pct(r.share)} ({pct(r.lo)}–{pct(r.hi)})", axis=1)}),
                hide_index=True)
            st.caption("Price and controversy are often mentioned as praise or as 'ignore the lawsuit'.")

    with tabs[2]:
        ft = analyze.friction_table(df).sort_values("share", ascending=False)
        ft["Topic"] = ft["topic"].map(LABEL)
        st.write(f"Complaint topics raised inside **thumbs-up** reviews (n={int(ft['n_thumbs_up'].iloc[0])}). "
                 "These point to fixable friction rather than lost interest.")
        base = alt.Chart(ft).encode(y=alt.Y("Topic:N", sort=list(ft["Topic"]), title=None))
        st.altair_chart((base.mark_bar(color="#5a6b85").encode(
            x=alt.X("share:Q", axis=alt.Axis(format="%", tickCount=7), title="Share of thumbs-up reviews"),
            tooltip=["Topic", "k", alt.Tooltip("share:Q", format=".1%")]) +
            base.mark_rule(color=ERR, strokeWidth=1.6).encode(x="lo:Q", x2="hi:Q")).properties(height=320),
            width="stretch")
        st.dataframe(ft[["Topic", "k", "k_en", "k_ja", "k_zh"]].rename(
            columns={"k": "All", "k_en": "English", "k_ja": "Japanese", "k_zh": "Chinese"}), hide_index=True)
        st.caption("A lenient labelling bar: mild remarks like 'a bit grindy but I love it' count. "
                   "In English validation, a stricter human bar agreed on only 2 of 9 grind tags.")

    with tabs[3]:
        nb = df.groupby("playtime_bucket", observed=False).size().reindex(config.BUCKETS, fill_value=0)
        labels_b = {b: f"{b} (n={nb[b]})" for b in config.BUCKETS}
        pp = analyze.playtime_share(df)
        pp = pp[pp["topic"].isin(order_raw[:4])].copy()
        pp["group"] = pp["group"].map(labels_b)
        order_b = [labels_b[b] for b in config.BUCKETS]
        st.altair_chart(_bars(_prep(pp), [LABEL(t) for t in order_raw[:4]], order_b,
                              alt.Scale(domain=order_b, range=BUCKET_RANGE), "Playtime at review"), width="stretch")
        st.caption("Descriptive only. Long-playtime reviewers are survivors who tolerated the late game; "
                   "the under-20h bucket is small.")

    with tabs[4]:
        vs, bt = config.pub() / "validation_scores.csv", config.pub() / "validation_by_topic.csv"
        if vs.exists():
            v = pd.read_csv(vs)
            if "reference" not in v:
                v["reference"] = "blind"
            ci = lambda r, a, lo, hi: f"{pct(r[a])} ({pct(r[lo])}–{pct(r[hi])})"
            st.subheader("English hand validation (60 reviews, single annotator)")
            for ref, g in v.groupby("reference", sort=False):
                st.write("**Original blind labels** (independent of the AI labels)" if ref == "blind" else
                         "**After adjudication.** The author re-reviewed every disagreement after seeing the AI labels, "
                         "so these scores are optimistic and are not an independent accuracy measure. "
                         "They show how much of the gap was a threshold difference or a slip in the reference.")
                st.dataframe(pd.DataFrame({
                    "Language": g["group"].map(NAMES), "Reviews": g["n_reviews"],
                    "Sentiment accuracy (95% CI)": g.apply(lambda r: ci(r, "sentiment_acc", "sent_lo", "sent_hi"), axis=1),
                    "Topic precision (95% CI)": g.apply(lambda r: ci(r, "topic_precision", "prec_lo", "prec_hi"), axis=1),
                    "Topic recall (95% CI)": g.apply(lambda r: ci(r, "topic_recall", "rec_lo", "rec_hi"), axis=1)}),
                    hide_index=True)
            mp = config.pub() / "results" / "mood_agreement.csv"
            if mp.exists():
                m = pd.read_csv(mp).set_index("measure")
                line = lambda name: f"{int(m.loc[name, 'k'])} of {int(m.loc[name, 'n'])} ({m.loc[name, 'share']:.1%})"
                st.caption("Almost every review is positive, so sentiment accuracy looks high: always answering \"positive\" would "
                           f"match {line('random sample: always answering positive')}. On reviews with an AI complaint tag, the AI and "
                           f"the hand reading agree on {line('reviews with an AI complaint tag: AI and hand agree')}.")
            if bt.exists():
                t = pd.read_csv(bt)
                if "reference" not in t:
                    t["reference"] = "blind"
                t = t[t["reference"] == "blind"]
                kind = lambda x: ("complaint" if x in config.COMPLAINT_TOPICS else
                                  "context" if x in config.CONTEXT_TOPICS else "praise / other")
                with st.expander("Per-topic counts, blind labels (small counts; read as counts, not rates)"):
                    st.dataframe(pd.DataFrame({
                        "Topic": t["topic"].map(LABEL), "Type": t["topic"].map(kind),
                        "Both tagged": t["tp"], "AI only": t["fp"], "Human only": t["fn"]}), hide_index=True, width="stretch")
            cap = config.pub() / "validation_complaint_audit.csv"
            if cap.exists():
                ca = pd.read_csv(cap)
                with st.expander("Complaint-tag audit (English): every AI complaint tag was hand-checked"):
                    st.caption("Precision is exact for the AI's complaint tags (all were checked). Recall uses a random "
                               "sample of reviews with no AI complaint tag, scaled up; its interval is a bootstrap.")
                    for ref, g in ca.groupby("reference", sort=False):
                        st.write({"blind": "**Original blind labels**",
                                  "corrected": "**With five labels corrected.** Five thumbs-down reviews had been read as positive, so the "
                                               "author reread them, knowing they were in doubt. These five are not blind."}
                                 .get(ref, "**After adjudication** (optimistic; not independent)"))
                        st.dataframe(pd.DataFrame({
                            "Topic": g["topic"].map(LABEL), "AI tags": g["ai_tags"],
                            "Precision (95% CI)": g.apply(lambda r: ci(r, "precision", "prec_lo", "prec_hi"), axis=1),
                            "Recall (95% CI)": g.apply(lambda r: ci(r, "recall", "rec_lo", "rec_hi"), axis=1)}),
                            hide_index=True, width="stretch")
            st.info("Japanese and Chinese: **not independently validated.**")
            st.caption("The AI applied a more lenient complaint threshold than the human reference, especially "
                       "for grind. Intervals treat tags as independent, so they are slightly too narrow.")
        else:
            st.write("Validation scores not yet generated.")

    with tabs[5]:
        ctxp = config.pub() / "collection_context.json"
        if ctxp.exists():
            cx = json.loads(ctxp.read_text(encoding="utf-8"))
            when = pd.to_datetime(cx.get("collected_at"), errors="coerce")
            when_txt = f"{when:%B} {when.day}, {when.year}" if pd.notna(when) else str(cx.get("collected_at"))
            st.write(f"Collected: {when_txt}. Notes: {cx.get('manual_notes')}")
            latin = lambda t: sum(c.isascii() for c in t) / max(len(t), 1) >= 0.9
            news = [n for n in cx.get("recent_steam_news", []) if "title" in n and latin(n["title"])][:5]
            if news:
                st.write("Recent Steam news in the window:")
                st.dataframe(pd.DataFrame(news)[["date", "title"]], hide_index=True)
        audit = config.pub() / "audit_findings.csv"
        if audit.exists():
            a = analyze.crosscheck(df, audit)
            if not a["finding"].astype(str).str.startswith("<").all():
                st.subheader("Cross-check with the Pal Balance Audit")
                st.table(pd.DataFrame({
                    "Audit finding": a["finding"], "Review topic": a["topics"].map(LABEL),
                    "Reviews mentioning it": a["k"].astype(str) + " of " + a["n"].astype(str),
                    "Share (95% CI)": a.apply(lambda r: f"{pct(r.share)} ({pct(r.lo)}\u2013{pct(r.hi)})", axis=1),
                    "Note": a["note"].fillna("")}).set_index("Audit finding"))
                st.caption("Descriptive: reviews can show whether players raise an area, not confirm a specific finding.")
        st.markdown(
            "**Limitations**\n\n"
            "- Snapshot of the newest reviews; cannot say what brought players back or whether complaints are growing.\n"
            "- Recency bias: reviews reflect a sale, patch or the 2026 Steam Awards period. Windows differ by language.\n"
            "- About 200 reviews per language; only large differences are reported.\n"
            "- Reviews under 20 characters were excluded, so thumbs-up share is probably below the platform-wide rate.\n"
            "- Steam reviewers are self-selected; console players are invisible.\n"
            "- AI labels fail on slang and sarcasm; chat labelling is not perfectly reproducible, so labels are committed.\n")