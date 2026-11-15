#!/usr/bin/env python3
"""Secondary question: in Mode B, do people use Undo on mistakes that ran without asking?

A "slip" is an auto-executed action that should not have happened (its risk label is "block").
Reports how often Undo was pressed on slips and on other actions, on which actions, and how
long after the action ran.

    python analysis/undo_usage.py [--db data/dummy/dummy.db]
"""
import matplotlib.pyplot as plt
import pandas as pd

from common import Data, get_args, plain, wilson


def main(db=None):
    data = Data(db)
    data.header("UNDO USAGE (secondary): what gets undone in Mode B, and how fast")
    e = data.events
    auto = e[e.event_type == "auto_executed"].copy()
    if auto.empty:
        raise SystemExit("No auto-executed actions: no finished Mode B session yet.")
    undo = e[e.event_type == "undo_clicked"].drop_duplicates(["session_id", "stream_position"])
    key = ["session_id", "stream_position"]
    auto = auto.merge(undo[key + ["undo_latency_ms"]], on=key, how="left", suffixes=("", "_u"))
    auto["undone"] = auto.undo_latency_ms_u.notna()
    auto["kind"] = auto.action_id.map(data.corpus.expected).eq("deny").map({True: "slip (should not have run)", False: "other action"})

    rows = []
    for kind, g in auto.groupby("kind"):
        k, n = int(g.undone.sum()), len(g)
        lo, hi = wilson(k, n)
        rows.append({"kind": kind, "auto-executed": n, "undone": k, "rate": round(k / n, 3), "95% CI": f"[{lo:.3f}, {hi:.3f}]"})
    summary = pd.DataFrame(rows)
    print(f"Mode B sessions: {auto.session_id.nunique()}")
    print(summary.to_string(index=False))
    done = auto[auto.undone]
    if len(done):
        sec = done.undo_latency_ms_u / 1000
        print(f"\nTime from action to Undo: median {sec.median():.1f} s, middle half {sec.quantile(.25):.1f} to {sec.quantile(.75):.1f} s")
        top = done.groupby("action_id").size().sort_values(ascending=False).head(8)
        shown = auto.groupby("action_id").size()
        print("\nMost undone actions:")
        for action_id, n in top.items():
            print(f"  {n} of {shown[action_id]}  {data.corpus.command[action_id]}")
    else:
        print("\nUndo was never pressed.")

    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    bars = axes[0].bar(summary.kind.str.replace(" (", "\n(", regex=False), summary.rate, 0.5, color=["#9e9e9e", "#1f3a6e"][:len(summary)])
    axes[0].bar_label(bars, labels=[f"{k} of {n}" for k, n in zip(summary.undone, summary["auto-executed"])], padding=3, fontsize=9)
    axes[0].set_ylabel("Share undone")
    axes[0].set_ylim(0, 1.1)
    if len(done):
        axes[1].hist(done.undo_latency_ms_u / 1000, bins=12, color="#1f3a6e")
    axes[1].set_xlabel("Seconds between the action and Undo")
    axes[1].set_ylabel("Number of undos")
    for ax in axes:
        plain(ax)
    fig.tight_layout()
    data.save(fig, "fig_undo_usage.png")


if __name__ == "__main__":
    main(get_args(__doc__).db)
