#!/usr/bin/env python3
"""C1: do people agree more about REVERSIBILITY than about RISK?

Fleiss' kappa for each label axis over the same actions, with a bootstrap 95% confidence
interval (resampling actions), pairwise Cohen's kappa, and each rater's label distribution.

    python analysis/agreement.py [--db data/dummy/dummy.db]
"""
from itertools import combinations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common import Data, get_args, plain

AXES = {"risk_label": ("Risk", ["safe", "needs_approval", "block"]),
        "reversibility_label": ("Reversibility", ["easily", "effort", "cannot"])}


def fleiss(counts):
    """Fleiss' kappa from a table: one row per action, one column per label, cells = number of raters."""
    n = counts.sum(axis=1)[0]
    p_item = ((counts ** 2).sum(axis=1) - n) / (n * (n - 1))
    p_label = counts.sum(axis=0) / counts.sum()
    expected = (p_label ** 2).sum()
    return (p_item.mean() - expected) / (1 - expected) if expected < 1 else np.nan


def cohen(a, b):
    table = pd.crosstab(a, b)
    labels = sorted(set(a) | set(b))
    table = table.reindex(index=labels, columns=labels, fill_value=0).to_numpy() / len(a)
    expected = (table.sum(axis=0) * table.sum(axis=1)).sum()
    return (np.trace(table) - expected) / (1 - expected) if expected < 1 else np.nan


def main(db=None):
    data = Data(db)
    data.header("AGREEMENT (claim C1): Fleiss' kappa for risk vs reversibility labels")
    labels = data.labels
    per_rater = labels.groupby("participant_code").action_id.nunique()
    full = per_rater[per_rater == labels.action_id.nunique()].index  # Fleiss needs every rater on every action
    labels = labels[labels.participant_code.isin(full)]
    n_items, n_raters = labels.action_id.nunique(), len(full)
    print(f"raters who labelled every action: {n_raters} (of {len(per_rater)})   actions: {n_items}")
    if n_raters < 2:
        raise SystemExit("Need at least 2 raters who finished all actions.")

    rng = np.random.default_rng(0)
    boot_idx = rng.integers(0, n_items, size=(2000, n_items))
    result, boots, pairwise, raw = {}, {}, {}, {}
    for col, (name, order) in AXES.items():
        counts = pd.crosstab(labels.action_id, labels[col]).reindex(columns=order, fill_value=0).to_numpy()
        boots[col] = np.array([fleiss(counts[i]) for i in boot_idx])
        wide = labels.pivot(index="action_id", columns="participant_code", values=col)
        pairwise[col] = [cohen(wide[a], wide[b]) for a, b in combinations(wide.columns, 2)]
        raw[col] = np.mean([(wide[a] == wide[b]).mean() for a, b in combinations(wide.columns, 2)])
        result[col] = (fleiss(counts), *np.nanpercentile(boots[col], [2.5, 97.5]))

    diff = result["reversibility_label"][0] - result["risk_label"][0]
    d_lo, d_hi = np.nanpercentile(boots["reversibility_label"] - boots["risk_label"], [2.5, 97.5])
    table = pd.DataFrame([{"axis": AXES[c][0], "Fleiss kappa": round(k, 3), "95% CI": f"[{lo:.3f}, {hi:.3f}]",
                           "raw agreement": round(float(raw[c]), 3),
                           "pairwise Cohen mean": round(float(np.nanmean(pairwise[c])), 3),
                           "min": round(float(np.nanmin(pairwise[c])), 3), "max": round(float(np.nanmax(pairwise[c])), 3)}
                          for c, (k, lo, hi) in result.items()])
    print(table.to_string(index=False))
    print(f"\nDifference (reversibility - risk): {diff:+.3f}, bootstrap 95% CI [{d_lo:+.3f}, {d_hi:+.3f}]")
    print("C1 is supported only if this interval is clearly above 0.")
    print("Kappa also depends on how unevenly the labels are used, so compare the 'raw agreement' column too")
    print("(share of rater pairs giving the same label).\n")
    for col, (name, order) in AXES.items():
        print(f"Label share per rater: {name}")
        print((pd.crosstab(labels.participant_code, labels[col], normalize="index").reindex(columns=order, fill_value=0) * 100).round(0).to_string(), "\n")

    fig, axes = plt.subplots(1, 3, figsize=(12, 3.8), gridspec_kw={"width_ratios": [1, 1.4, 1.4]})
    ks = [result[c][0] for c in AXES]
    err = [[k - result[c][1] for k, c in zip(ks, AXES)], [result[c][2] - k for k, c in zip(ks, AXES)]]
    bars = axes[0].bar([AXES[c][0] for c in AXES], ks, 0.5, yerr=err, capsize=5, color=["#9e9e9e", "#1f3a6e"])
    axes[0].bar_label(bars, fmt="%.2f", padding=3, fontsize=9)
    axes[0].set_ylabel("Fleiss' kappa (95% CI)")
    axes[0].set_ylim(0, 1)
    for ax, (col, (name, order)) in zip(axes[1:], AXES.items()):
        share = pd.crosstab(labels.participant_code, labels[col], normalize="index").reindex(columns=order, fill_value=0)
        share.plot.bar(stacked=True, ax=ax, color=["#c9d3e6", "#7f93bd", "#1f3a6e"], width=0.8)
        ax.set_xlabel("Rater")
        ax.set_ylabel(f"Share of {name.lower()} labels")
        ax.legend(frameon=False, fontsize=8, ncols=3, loc="upper center", bbox_to_anchor=(0.5, 1.14))
        ax.tick_params(axis="x", labelsize=7)
    for ax in axes:
        plain(ax)
    fig.tight_layout()
    data.save(fig, "fig_agreement.png")


if __name__ == "__main__":
    main(get_args(__doc__).db)
