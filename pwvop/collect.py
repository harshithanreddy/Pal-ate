"""Collect the newest usable Steam reviews per language group.

Run on a machine with internet access:  python -m pwvop.collect
Writes:
  data/private/raw_reviews.jsonl   (text; gitignored, never published)
  data/public/reviews_meta.csv     (no text, no author IDs)
  data/public/collection_context.json
"""
import argparse, csv, datetime as dt, json, time, urllib.error, urllib.parse, urllib.request
from . import config

# Valve deprecated store.steampowered.com/appreviews; this is the replacement (no key needed).
API = "https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/?{qs}"
NEWS = "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid={app}&count=15&maxlength=0"
FILTER_RECENT = 1      # EUserReviewsAppReviewsFilter
REVIEW_TYPE_ALL = 0    # EUserReviewsReviewType
PURCHASE_ALL = 1       # EUserReviewsPurchaseType


def _get(url, retries=3):
    last, body = None, ""
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) pwvop-portfolio/0.1",
                "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read().decode("utf-8", "replace")
            return json.loads(body)
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}: {e.read()[:200]!r}"
            if e.code == 429:
                time.sleep(30)
        except json.JSONDecodeError:
            last = f"non-JSON response: {body[:200]!r}"
        except Exception as e:
            last = repr(e)
        time.sleep(2 * (i + 1))
    raise RuntimeError(f"Steam request failed: {url}\n{last}")


def usable(text: str) -> bool:
    return len(text.strip()) >= config.MIN_CHARS


def fetch_page(api_lang, cursor, per_page=100):
    payload = {"appid": config.APP_ID, "filter": FILTER_RECENT, "languages": [api_lang],
               "num_per_page": per_page, "review_type": REVIEW_TYPE_ALL,
               "purchase_type": PURCHASE_ALL, "cursor": cursor}
    data = _get(API.format(qs=urllib.parse.urlencode({"input_json": json.dumps(payload)})))
    return data.get("response", data)  # Steam service APIs usually wrap in "response"


def fetch_language(api_lang, target, max_pages=20, sleep=1.0):
    out, seen, cursor = [], set(), "*"
    for _ in range(max_pages):
        data = fetch_page(api_lang, cursor)
        revs = data.get("reviews", [])
        if not revs or data.get("cursor") in (None, cursor):
            break
        cursor = data["cursor"]
        for r in revs:
            rid = str(r["recommendationid"])
            if rid in seen or not usable(r.get("review", "")):
                continue
            seen.add(rid)
            out.append({
                "steam_rid": rid, "text": " ".join(r["review"].split()),
                "timestamp": r["timestamp_created"], "voted_up": int(bool(r["voted_up"])),
                "playtime_h": round(r["author"].get("playtime_at_review", 0) / 60, 1),
                "api_lang": api_lang})
        if len(out) >= target:
            break
        time.sleep(sleep)
    return out


def news_context():
    try:
        items = _get(NEWS.format(app=config.APP_ID))["appnews"]["newsitems"]
        return [{"date": dt.datetime.fromtimestamp(i["date"], dt.timezone.utc).date().isoformat(),
                 "title": i["title"], "url": i["url"]} for i in items]
    except Exception as e:  # best effort only
        return [{"error": str(e)}]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-group", type=int, default=200)
    ap.add_argument("--max-pages", type=int, default=20)
    ap.add_argument("--probe", action="store_true", help="fetch 3 English reviews, print, and exit")
    a = ap.parse_args()
    if a.probe:
        d = fetch_page("english", "*", per_page=3)
        print("keys:", sorted(d.keys()), "| reviews:", len(d.get("reviews", [])))
        for r in d.get("reviews", []):
            print(r["timestamp_created"], r["voted_up"], r["author"].get("playtime_at_review"), r["review"][:60])
        return

    raw, meta = [], []
    for g, langs in config.GROUPS.items():
        pool = []
        for l in langs:
            pool += fetch_language(l, a.per_group, a.max_pages)
        pool.sort(key=lambda r: -r["timestamp"])
        pool = pool[: a.per_group]
        for i, r in enumerate(pool, 1):
            rid = f"{g}_{i:04d}"
            raw.append({"id": rid, "group": g, **r})
            meta.append({"id": rid, "group": g, "timestamp": r["timestamp"],
                         "voted_up": r["voted_up"], "playtime_h": r["playtime_h"]})
        print(f"{g}: {len(pool)} reviews")

    with open(config.priv() / "raw_reviews.jsonl", "w", encoding="utf-8") as f:
        for r in raw:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(config.pub() / "reviews_meta.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "group", "timestamp", "voted_up", "playtime_h"])
        w.writeheader(); w.writerows(meta)
    ctx = {"collected_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "per_group_target": a.per_group, "min_chars": config.MIN_CHARS,
           "recent_steam_news": news_context(),
           "manual_notes": "EDIT ME: any sale or patch active in the window"}
    (config.pub() / "collection_context.json").write_text(json.dumps(ctx, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Done. Edit data/public/collection_context.json manual_notes.")


if __name__ == "__main__":
    main()