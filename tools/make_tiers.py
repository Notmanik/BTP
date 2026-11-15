#!/usr/bin/env python3
"""Writes data/phase1_tiers.json: the tier of every action, which Mode B uses to decide what to ask about.

  python tools/make_tiers.py                 majority reversibility label from the Phase 1 labels in the database
  python tools/make_tiers.py --placeholder   NO Phase 1 data yet: copy our own ground-truth labels (clearly marked)

Majority rule: the label most raters chose. On a tie the more cautious label wins
(cannot > effort > easily). Actions with fewer than --min-raters labels get no tier,
and the app treats an action with no tier as irreversible (it asks).
"""
import argparse
import json
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import config  # noqa: E402
from app.stream import TIER_OF, load_corpus  # noqa: E402

CAUTION = ["easily", "effort", "cannot"]  # later = more cautious

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("--placeholder", action="store_true")
p.add_argument("--db", default=None)
p.add_argument("--min-raters", type=int, default=3)
args = p.parse_args()
cfg = config.load(db_override=args.db)
corpus = load_corpus(cfg)
meta = {"created": time.strftime("%Y-%m-%d %H:%M")}

if args.placeholder:
    tiers = {i: TIER_OF[a["ground_truth_reversible"]] for i, a in corpus.items()}
    meta.update(source="PLACEHOLDER", n_raters=0,
                note="Copied from our own ground-truth labels. NOT Phase 1 data. Replace before the real study.")
else:
    con = sqlite3.connect(config.path(cfg["database"]))
    synthetic = con.execute("SELECT value FROM meta WHERE key='synthetic'").fetchone()
    votes = {}
    for action_id, label in con.execute("SELECT action_id, reversibility_label FROM labels"):
        votes.setdefault(action_id, []).append(label)
    raters = con.execute("SELECT COUNT(DISTINCT participant_code) FROM labels").fetchone()[0]
    tiers, ties, thin = {}, [], []
    for action_id in corpus:
        got = votes.get(action_id, [])
        if len(got) < args.min_raters:
            thin.append(action_id)
            continue
        counts = Counter(got)
        top = max(counts.values())
        winners = [l for l in CAUTION if counts.get(l) == top]
        if len(winners) > 1:
            ties.append(action_id)
        tiers[action_id] = TIER_OF[winners[-1]]
    meta.update(source="SYNTHETIC TEST LABELS" if synthetic and synthetic[0] == "1" else "phase1_majority",
                n_raters=raters, min_raters=args.min_raters, ties_resolved_cautiously=ties, no_tier_too_few_labels=thin)
    print(f"raters: {raters}   ties: {len(ties)}   actions with too few labels (will be asked about): {len(thin)}")

out = config.path(cfg["tiers"]["source"])
out.write_text(json.dumps({"meta": meta, "tiers": tiers}, indent=1), encoding="utf-8")
print(f"{cfg['tiers']['source']}: {len(tiers)} tiers, source = {meta['source']}", dict(Counter(tiers.values())))
