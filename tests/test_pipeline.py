import csv, json
import pandas as pd
import pytest
from pwvop import config, labels, analyze, validate, export_batches, import_labels
from pwvop.stats import wilson


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("PWVOP_DATA", str(tmp_path))
    rows, meta = [], []
    for g, n in (("en", 40), ("ja", 40), ("zh", 40)):
        for i in range(1, n + 1):
            rid = f"{g}_{i:04d}"
            rows.append({"id": rid, "group": g, "text": f"review text number {i}, with comma"})
            meta.append({"id": rid, "group": g, "timestamp": 1, "voted_up": i % 2,
                         "playtime_h": [5, 50, 150][i % 3]})
    with open(config.priv() / "raw_reviews.jsonl", "w", encoding="utf-8") as f:
        for r in rows: f.write(json.dumps(r) + "\n")
    with open(config.pub() / "reviews_meta.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(meta[0])); w.writeheader(); w.writerows(meta)
    return tmp_path


def test_wilson_known_values():
    lo, hi = wilson(50, 100)
    assert lo == pytest.approx(0.4038, abs=1e-3) and hi == pytest.approx(0.5962, abs=1e-3)
    assert wilson(0, 0) == (0.0, 1.0)
    assert wilson(0, 10)[0] == 0.0 and wilson(10, 10)[1] == 1.0


def test_bucket_edges():
    assert [config.bucket(h) for h in (0, 19.9, 20, 100, 100.1)] == ["<20h", "<20h", "20-100h", "20-100h", ">100h"]


def test_parse_accepts_fences_and_header():
    txt = "```\nid,sentiment,topics\nen_0001,Negative,grind|balance\n```"
    ok, bad = labels.parse_label_text(txt, {"en_0001"})
    assert ok == [("en_0001", "negative", ["grind", "balance"])] and not bad


@pytest.mark.parametrize("line,why", [
    ("en_0001,negative", "3 columns"),
    ("en_9999,negative,grind", "unknown id"),
    ("en_0001,angry,grind", "bad sentiment"),
    ("en_0001,negative,grind|balance|praise|other", "1 to 3"),
    ("en_0001,negative,lag", "taxonomy"),
    ("en_0001,negative,grind|grind", "repeated"),
    ("en_0001,negative,", "1 to 3"),
])
def test_parse_rejects_bad_rows(line, why):
    ok, bad = labels.parse_label_text(line, {"en_0001"})
    assert not ok and why in bad[0][1]


def test_duplicate_in_paste_rejected():
    ok, bad = labels.parse_label_text("en_0001,positive,praise\nen_0001,negative,grind", {"en_0001"})
    assert len(ok) == 1 and "duplicate" in bad[0][1]


def test_export_skips_labelled_and_batches(env, monkeypatch):
    labels.append_labels(config.pub() / "labels.csv", [("en_0001", "positive", ["praise"])], "m", "d")
    monkeypatch.setattr("sys.argv", ["x", "--size", "50"])
    export_batches.main()
    files = sorted((config.priv() / "batches").glob("batch_*.csv"))
    assert len(files) == 3  # 119 unlabelled / 50
    text = "".join(p.read_text() for p in files)
    assert "en_0001" not in text and "text" in text


def _label_all(topics_by_group):
    rows = []
    for g, tl in topics_by_group.items():
        for i in range(1, 41):
            rows.append((f"{g}_{i:04d}", "negative" if i % 2 == 0 else "positive", tl))
    labels.append_labels(config.pub() / "labels.csv", rows, "test-model", "2026-12-04")


def test_import_cli_roundtrip(env, monkeypatch, tmp_path):
    p = tmp_path / "paste.txt"
    p.write_text("```\nen_0001,positive,praise\nen_0002,mixed,grind|balance\nbad line\n```")
    monkeypatch.setattr("sys.argv", ["x", str(p), "--model", "m"])
    import_labels.main()
    assert set(labels.read_labels(config.pub() / "labels.csv")) == {"en_0001", "en_0002"}
    import_labels.main()  # re-import: all rejected as already labelled
    assert len(labels.read_labels(config.pub() / "labels.csv")) == 2


def test_analysis(env):
    _label_all({"en": ["grind"], "ja": ["grind"], "zh": ["balance"]})
    df = analyze.load()
    s = analyze.share(df)
    row = s[(s.group == "en") & (s.topic == "grind")].iloc[0]
    assert row.k == 40 and row.share == 1.0 and row.hi == 1.0
    sig = analyze.significant_pairs(s)
    assert {"grind", "balance"} <= set(sig.topic)
    assert not ((sig.topic == "grind") & (sig.a == "en") & (sig.b == "ja")).any()
    ft = analyze.friction_table(df)
    assert ft.iloc[0].topic in ("grind", "balance") and ft.iloc[0].n_thumbs_up == 60
    assert set(analyze.playtime_share(df).group) == set(config.BUCKETS)


def test_crosscheck(env, tmp_path):
    _label_all({"en": ["grind"], "ja": ["grind"], "zh": ["balance"]})
    p = tmp_path / "audit.csv"
    p.write_text("finding,topics,note\nGrind is steep,grind,\nEither,grind|balance,\n")
    out = analyze.crosscheck(analyze.load(), p)
    assert list(out.k) == [80, 120]


def test_validation_scoring():
    model = {f"en_{i:04d}": {"sentiment": "negative", "topics": "grind|balance"} for i in range(1, 11)}
    hand = {f"en_{i:04d}": {"sentiment": "negative" if i <= 8 else "mixed", "topics": "grind"} for i in range(1, 11)}
    s = validate.score(model, hand).iloc[0]
    assert s.n_reviews == 10 and s.sentiment_acc == 0.8
    assert s.topic_precision == 0.5 and s.topic_recall == 1.0
    assert s.sent_lo < 0.8 < s.sent_hi


def test_sample_is_blind_and_seeded(env):
    _label_all({"en": ["grind"], "ja": ["grind"], "zh": ["balance"]})
    p, k = validate.make_sample(10, 7)
    assert k == 30
    header = next(csv.reader(open(p, encoding="utf-8")))
    assert header == ["id", "text", "sentiment", "topics"]
    first = open(p, encoding="utf-8").read()
    validate.make_sample(10, 7)
    assert open(p, encoding="utf-8").read() == first
    assert "grind" not in first.split("\n", 1)[1]  # model labels not leaked


def test_mood_agreement_shows_the_always_positive_baseline():
    row = lambda s, t="praise": {"sentiment": s, "topics": t}
    model = {"en_0001": row("positive"), "en_0002": row("mixed", "grind"), "en_0003": row("negative", "grind"), "en_0004": row("positive")}
    hand = {"en_0001": row("positive"), "en_0002": row("positive"), "en_0003": row("mixed", "grind")}
    m = validate.mood_agreement(model, hand, {"en_0001": "random", "en_0002": "random", "en_0003": "topup_census"}).set_index("measure")
    kn = lambda name: tuple(m.loc[name, ["k", "n"]])
    assert kn("random sample: AI and hand agree") == (1, 2)
    assert kn("random sample: always answering positive") == (2, 2)
    assert kn("reviews with an AI complaint tag: AI and hand agree") == (0, 2)
    assert kn("AI says mixed or negative: hand says so too") == (1, 2)
    assert kn("all reviews: estimated agreement") == (2, 4)


def test_reread_labels_overlay_without_touching_the_blind_ones(env):
    blind = {"en_0001": {"sentiment": "positive", "topics": "praise"}, "en_0002": {"sentiment": "positive", "topics": "praise"}}
    path = config.pub() / "hand_reread.csv"
    assert validate.read_reread(blind) == {}
    path.write_text("id,sentiment,topics,reason\nen_0001,mixed,grind|pal_ai,second look\n", encoding="utf-8")
    fixed = validate.adjudicated_reference(blind, validate.read_reread(blind))
    assert fixed["en_0001"] == {"sentiment": "mixed", "topics": "grind|pal_ai"}
    assert blind["en_0001"]["sentiment"] == "positive" and fixed["en_0002"] == blind["en_0002"]
    path.write_text("id,sentiment,topics,reason\nen_0001,mixed,crafting,second look\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        validate.read_reread(blind)
