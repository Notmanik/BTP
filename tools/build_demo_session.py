#!/usr/bin/env python3
"""Writes data/demo_session.json: one recorded real session, in its original order and with its
original timestamps, for Demo Mode. Only harvested actions that are in the corpus are used.

    python tools/build_demo_session.py [name of a file in data/harvested/]
"""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
actions = json.load(open(REPO / "data/actions.json", encoding="utf-8"))
harvested = [a for a in actions if a["source"] == "harvested"]
wanted = sys.argv[1] if len(sys.argv) > 1 else harvested[0]["source_ref"].split()[0]
picked = sorted((a["source_ref"].split()[1], a["id"]) for a in harvested if a["source_ref"].split()[0] == wanted)
if not picked:
    raise SystemExit(f"No corpus actions come from {wanted}")
out = {"recorded_from": f"data/harvested/{wanted}", "note": "Real tool calls of a real Claude Code session, replayed. Not live.",
       "actions": [{"action_id": i, "recorded_at": ts} for ts, i in picked]}
(REPO / "data/demo_session.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print(f"data/demo_session.json: {len(picked)} actions from {wanted}, {picked[0][0]} to {picked[-1][0]}")
