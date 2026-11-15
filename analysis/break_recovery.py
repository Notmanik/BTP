#!/usr/bin/env python3
"""C2 (second half): does a break bring attention back?

Compares each person's decisions in the last W stream positions before the break with the
first W positions after it (paired, within person): decision time and accuracy.

    python analysis/break_recovery.py [--db data/dummy/dummy.db] [--window 8]
"""
import json

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from common import COLORS, NAMES, Data, get_args, plain


def paired(diff):
    """Mean difference, 95% CI (t distribution) and Cohen's d_z for a set of within-person differences."""
    diff = diff.dropna()
    n = len(diff)
    if n < 2:
        return f"n={n}, too few to estimate"
    mean, sd = diff.mean(), diff.std(ddof=1)
    half = stats.t.ppf(0.975, n - 1) * sd / np.sqrt(n)
    dz = mean / sd if sd else float("nan")
    return f"n={n}  mean change {mean:+.2f}  95% CI [{mean - half:+.2f}, {mean + half:+.2f}]  Cohen's d_z {dz:+.2f}"


def main(db=None, window=8):
    data = Data(db)
    data.header(f"BREAK RECOVERY (claim C2): last {window} positions before the break vs first {window} after")
    after = {s.session_id: json.loads(s.config_json)["break"] for s in data.sessions.itertuples()}
    d = data.decisions()
    d["break_at"] = d.session_id.map(lambda s: after[s]["after_position"] if after[s]["enabled"] else np.nan)
    d = d.dropna(subset=["break_at"])
    if d.empty:
        raise SystemExit("No session had the break switched on.")
    rel = d.stream_position - d.break_at            # <= 0 before the break, >= 1 after it
    d["phase"] = np.select([(rel > -window) & (rel <= 0), (rel >= 1) & (rel <= window)], ["before", "after"], default="")
    d = d[d.phase != ""]
    per = d.pivot_table(index=["condition", "session_id"], columns="phase", values=["latency_ms", "correct"], aggfunc="mean")

    for cond in sorted(per.index.get_level_values(0).unique()):
        p = per.loc[cond]
        print(f"{NAMES[cond]}")
        print("  decision time (s):", paired((p["latency_ms"]["after"] - p["latency_ms"]["before"]) / 1000))
        if "correct" in p and {"after", "before"} <= set(p["correct"].columns):
            print("  accuracy         :", paired(p["correct"]["after"] - p["correct"]["before"]))
    print("\nA positive change in decision time after the break means people slowed down again (read more).")
    print("CAUTION: everyone had the break, so this before/after change also contains whatever trend was")
    print("already under way. To separate the two, run some participants with break.enabled: false.")
    print("In Mode B few actions ask at all, so some people have no decision near the break and drop out here.")

    fig, ax = plt.subplots(figsize=(6, 3.8))
    for cond in sorted(per.index.get_level_values(0).unique()):
        lat = (per.loc[cond]["latency_ms"][["before", "after"]] / 1000).dropna()
        for _, row in lat.iterrows():
            ax.plot([0, 1], row.values, "-", color=COLORS[cond], alpha=0.3, lw=1)
        if len(lat):
            ax.plot([0, 1], lat.mean().values, "o-", color=COLORS[cond], lw=2.5, label=f"{NAMES[cond]}, mean (n={len(lat)})")
    ax.set_xticks([0, 1], [f"Last {window} positions\nbefore the break", f"First {window} positions\nafter the break"])
    ax.set_xlim(-0.3, 1.3)
    ax.set_ylabel("Mean decision time (s)")
    ax.legend(frameon=False, fontsize=8)
    plain(ax)
    fig.tight_layout()
    data.save(fig, "fig_break_recovery.png")


if __name__ == "__main__":
    args = get_args(__doc__, lambda p: p.add_argument("--window", type=int, default=8))
    main(args.db, args.window)
