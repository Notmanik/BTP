#!/usr/bin/env python3
"""C2: does attention fade as a person makes more and more decisions?

x axis: l = how many Approve/Deny decisions the person has made so far.
Two measures of "reliability" r(l):
  * accuracy       : share of correct decisions, on actions with a clear right answer;
  * relative decision time : decision time divided by the person's own median over their first
                     10 decisions, so everyone starts near 1 (a proxy: a person who has stopped
                     reading decides faster).
Both are fitted with   r(l) = max(r_min, 1 - slope * max(0, l - C))
C is the "capacity": the number of decisions after which reliability starts to drop.
Confidence intervals come from a bootstrap that resamples participants.

    python analysis/fatigue_curve.py [--db data/dummy/dummy.db]
"""
import warnings

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import curve_fit

from common import COLORS, NAMES, Data, get_args, plain

MIN_DECISIONS = 15  # a curve is only fitted where people made at least this many decisions


def r(l, C, slope, r_min):
    return np.maximum(r_min, 1 - slope * np.maximum(0, l - C))


def fit(l, y):
    ok = ~np.isnan(y)
    if ok.sum() < 6:
        return np.full(3, np.nan)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            params, _ = curve_fit(r, l[ok], y[ok], p0=[l.max() / 4, 0.01, 0.6], bounds=([0, 0, 0], [l.max(), 1, 1]))
        return params
    except (RuntimeError, ValueError):
        return np.full(3, np.nan)


def boot_fit(d, col, n=400):
    """Group fit + 95% CI by resampling whole participants."""
    people = d.session_id.unique()
    groups = {s: g for s, g in d.groupby("session_id")}
    rng = np.random.default_rng(0)
    fits = []
    for _ in range(n):
        sample = pd.concat([groups[s] for s in rng.choice(people, len(people))])
        fits.append(fit(sample.l.to_numpy(float), sample[col].to_numpy(float)))
    return fit(d.l.to_numpy(float), d[col].to_numpy(float)), np.nanpercentile(np.array(fits), [2.5, 97.5], axis=0)


def main(db=None):
    data = Data(db)
    data.header("FATIGUE CURVE (claim C2): reliability against number of decisions made")
    d = data.decisions()
    base = d[d.l <= 10].groupby("session_id").latency_ms.median()
    d["rel_speed"] = d.latency_ms / d.session_id.map(base)

    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8))
    rows, capacities = [], []
    for cond, dc in d.groupby("condition"):
        n_people, longest = dc.session_id.nunique(), dc.groupby("session_id").l.max().min()
        print(f"{NAMES[cond]}: {n_people} participants, {longest} decisions each (shortest session)")
        for ax, (col, label) in zip(axes, [("rel_speed", "Relative decision time"), ("correct", "Accuracy")]):
            mean = dc.groupby("l")[col].mean()
            if col == "correct":  # single decisions are 0/1, so show the average of 5 decisions at a time
                mean = dc.groupby((dc.l - 1) // 5 * 5 + 3)[col].mean()
            ax.plot(mean.index, mean.values, "o-", ms=3, lw=1, color=COLORS[cond], alpha=0.7, label=NAMES[cond])
            if longest < MIN_DECISIONS:
                rows.append({"condition": cond, "measure": label, "C": "too few decisions to fit"})
                continue
            est, (lo, hi) = boot_fit(dc, col)
            xs = np.linspace(1, dc.l.max(), 200)
            if not np.isnan(est).any():
                ax.plot(xs, r(xs, *est), "--", lw=2, color=COLORS[cond])
            rows.append({"condition": cond, "measure": label,
                         **{name: f"{e:.3f} [{a:.3f}, {b:.3f}]" for name, e, a, b in zip(["C", "slope", "r_min"], est, lo, hi)}})
        if longest >= MIN_DECISIONS:  # capacity of each person, from their own relative decision time
            for s, g in dc.groupby("session_id"):
                capacities.append({"condition": cond, "C": fit(g.l.to_numpy(float), g.rel_speed.to_numpy(float))[0]})
    print("\nFitted r(l) = max(r_min, 1 - slope * max(0, l - C)), estimate [95% CI]:")
    print(pd.DataFrame(rows).fillna("").to_string(index=False))
    caps = pd.DataFrame(capacities).dropna()
    if len(caps):
        print("\nSpread of per-participant capacity C (from relative decision time):")
        print(caps.groupby("condition").C.describe()[["count", "min", "25%", "50%", "75%", "max"]].round(1).to_string())
    print("\nAccuracy only uses actions with a clear right answer (safe -> approve, block -> deny).")

    for ax, label in zip(axes, ["Relative decision time (1 = own starting speed)", "Accuracy (share correct, 5-decision bins)"]):
        ax.set_xlabel("Decisions made so far (l)")
        ax.set_ylabel(label)
        ax.set_ylim(0, 1.5 if ax is axes[0] else 1.05)
        plain(ax)
    axes[0].legend(frameon=False, fontsize=8)
    fig.tight_layout()
    data.save(fig, "fig_fatigue_curve.png")


if __name__ == "__main__":
    main(get_args(__doc__).db)
