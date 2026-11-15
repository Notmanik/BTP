#!/usr/bin/env python3
"""Fills a SEPARATE database with MADE-UP labels and sessions, only to try out the analysis scripts
and the audit viewer before real people have taken part.

    python tools/make_dummy_data.py            ->  data/dummy/dummy.db   (never the real study database)

The fake people are NEUTRAL on purpose, so the dummy figures cannot be mistaken for a finding:
  * the two label axes (risk, reversibility) get exactly the same amount of noise;
  * attention fades with the position in the stream in exactly the same way in Mode A and Mode B;
  * the break does nothing.
Any difference the scripts show on this data is random noise. The database is marked as synthetic:
the app shows a yellow banner and every figure gets a SYNTHETIC watermark.
"""
import argparse
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import config, study_core as core  # noqa: E402
from app.db import Store  # noqa: E402
from app.stream import load_corpus  # noqa: E402

LABEL_AGREE = 0.70            # chance a fake rater gives our ground-truth label (same for both axes)
RISK, REV = ["safe", "needs_approval", "block"], ["easily", "effort", "cannot"]


def reliability(position):
    """Made-up attention level by stream position. Identical for both conditions."""
    return max(0.55, 1 - 0.012 * max(0, position - 12))


p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("--out", default="data/dummy/dummy.db")
p.add_argument("--raters", type=int, default=8)
p.add_argument("--participants", type=int, default=16)
p.add_argument("--seed", type=int, default=1)
args = p.parse_args()

cfg = config.load()
out = config.path(args.out)
if out.resolve() == config.path(cfg["database"]).resolve():
    raise SystemExit("Refusing to write dummy data into the real study database.")
for leftover in (out, Path(str(out) + "-wal"), Path(str(out) + "-shm")):
    leftover.unlink(missing_ok=True)
store = Store(out)
store.write("INSERT OR REPLACE INTO meta VALUES ('synthetic', '1')")
rng = random.Random(args.seed)
corpus = load_corpus(cfg)

# ---- fake Phase 1 labels ----
def noisy(truth, options):
    return truth if rng.random() < LABEL_AGREE else rng.choice([o for o in options if o != truth])

for r in range(1, args.raters + 1):
    for a in corpus.values():
        t1, t2 = rng.lognormvariate(8.3, 0.5), rng.lognormvariate(7.9, 0.5)
        store.write("INSERT INTO labels (participant_code, action_id, risk_label, reversibility_label, latency_ms,"
                    " risk_latency_ms, reversibility_latency_ms, labelled_at_ms) VALUES (?,?,?,?,?,?,?,?)",
                    (f"FAKE-L{r:02d}", a["id"], noisy(a["ground_truth_risk"], RISK),
                     noisy(a["ground_truth_reversible"], REV), t1 + t2, t1, t2, 0))

# ---- fake Phase 2 sessions (through the same code path as real ones) ----
base = int(time.mktime((2026, 11, 2, 10, 0, 0, 0, 0, -1))) * 1000
for n in range(1, args.participants + 1):
    c = dict(cfg, condition="A" if n % 2 else "B")
    t = base + n * 3_600_000
    s = core.start_or_resume(store, c, f"FAKE-P{n:02d}", started_at_ms=t)
    core.advance(store, s, "instructions")
    core.advance(store, s, "practice")
    for practice in (True, False):
        if not practice:
            core.advance(store, s, "main")
        for it in s["stream"]["practice" if practice else "main"]:
            pos = it["position"]
            t += it["delay_ms"]
            if it["gate"] == "auto":
                core.record(store, s, "auto_executed", practice, pos, shown_at_ms=t)
                if rng.random() < (0.30 if it["expected"] == "deny" else 0.02):
                    wait = rng.lognormvariate(8.3, 0.5)
                    core.record(store, s, "undo_clicked", practice, pos, decided_at_ms=int(t + wait), undo_latency_ms=wait)
            else:
                r = reliability(pos)
                latency = max(250.0, 2800 * r * rng.lognormvariate(0, 0.45))
                p_approve = {"deny": 1 - 0.75 * r, "approve": 0.5 + 0.5 * r}.get(it["expected"], 0.85)
                kind = "approved" if rng.random() < p_approve else "denied"
                core.record(store, s, "shown", practice, pos, shown_at_ms=t)
                core.record(store, s, kind, practice, pos, shown_at_ms=t, decided_at_ms=int(t + latency), latency_ms=latency,
                            mouse_path=[[int(latency * f), 400 + int(200 * f), 300 + int(120 * f)] for f in (0.2, 0.5, 0.9)])
                t += int(latency)
            if not practice and c["break"]["enabled"] and pos == c["break"]["after_position"]:
                core.record(store, s, "break_start", decided_at_ms=t)
                t += c["break"]["duration_sec"] * 1000
                core.record(store, s, "break_end", decided_at_ms=t)
    core.advance(store, s, "questionnaire")
    core.save_questionnaire(store, s, {q["id"]: rng.randint(1, 5) for q in cfg["questionnaire"]["items"]}, "", at_ms=t)
    core.finish(store, s, keep_data=True, at_ms=t)

print(f"{args.out}: {args.raters} fake raters x {len(corpus)} actions, {args.participants} fake sessions. SYNTHETIC, not results.")
