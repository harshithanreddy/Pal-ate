"""Shared constants and paths."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_ID = 1623730  # Palworld

SENTIMENTS = ("positive", "negative", "mixed")
TOPICS = (
    "performance", "crashes_bugs", "multiplayer_servers", "balance",
    "content_depth", "grind", "base_automation", "pal_ai", "controls_ui",
    "price_value", "controversy", "praise", "other",
)
# Topics that are often mentioned without being a complaint (e.g. "cheap for the price",
# "ignore the lawsuit"). Reported separately as mentions, never ranked as complaints.
CONTEXT_TOPICS = ("controversy", "price_value")
COMPLAINT_TOPICS = tuple(t for t in TOPICS if t not in ("praise", "other") + CONTEXT_TOPICS)

# Steam API language codes per analysis group. Chinese pools Simplified + Traditional.
GROUPS = {"en": ["english"], "ja": ["japanese"], "zh": ["schinese", "tchinese"]}
GROUP_NAMES = {"en": "English", "ja": "Japanese", "zh": "Chinese"}

MIN_CHARS = 20
BUCKETS = ("<20h", "20-100h", ">100h")


def bucket(hours: float) -> str:
    if hours < 20:
        return BUCKETS[0]
    if hours <= 100:
        return BUCKETS[1]
    return BUCKETS[2]


def data_dir() -> Path:
    return Path(os.environ.get("PWVOP_DATA", ROOT / "data"))


def pub() -> Path:
    p = data_dir() / "public"; p.mkdir(parents=True, exist_ok=True); return p


def priv() -> Path:
    p = data_dir() / "private"; p.mkdir(parents=True, exist_ok=True); return p