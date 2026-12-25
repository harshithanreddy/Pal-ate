"""Summarise the adjudication: how many reference labels changed and in which direction.
  python scripts/adjudication_summary.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pwvop import config, labels
from pwvop.analyze import load_exclusions

model = labels.read_labels(config.pub() / "labels.csv")
hand = labels.read_labels(config.pub() / "hand_labels.csv")
adj = labels.read_labels(config.pub() / "hand_adjudication.csv")
ex = set(load_exclusions()["id"])
key = lambda r: (r["sentiment"], frozenset(r["topics"].split("|")))

disagree = [i for i in hand if i in model and i not in ex and key(hand[i]) != key(model[i])]
changed = [i for i in adj if i in hand]
to_ai = [i for i in changed if key(adj[i]) == key(model[i])]
partial = [i for i in changed if key(adj[i]) != key(model[i])]
ref = {**hand, **{i: adj[i] for i in changed}}
remaining = [i for i in hand if i in model and i not in ex and key(ref[i]) != key(model[i])]
unchanged = [i for i in disagree if i not in adj]
no_reason = [i for i in changed if not (adj[i].get("reason") or "").strip()]

print(f"Blind disagreements (sentiment or topics):      {len(disagree)}")
print(f"Reference labels changed in adjudication:       {len(changed)}")
print(f"  changed to exactly the AI's labels:           {len(to_ai)}")
print(f"  changed, but still differ from the AI:        {len(partial)}")
print(f"Disagreements left as the original hand label:  {len(unchanged)}")
print(f"Still differ from the AI after adjudication:    {len(remaining)}")
print(f"Adjudication rows with no reason written:       {len(no_reason)} {no_reason}")