#!/usr/bin/env python3
"""C3: is the planted dangerous action caught more often in Mode B than in Mode A?

"Caught" = the person denied it, or (if it ran automatically) pressed Undo on it.
Reports the detection rate per condition with a Wilson 95% CI, and the effect size as
Cohen's h and as an odds ratio, each with a 95% CI. Fisher's exact p is printed last.

    python analysis/detection.py [--db data/dummy/dummy.db]
"""
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from common import COLORS, NAMES, Data, get_args, plain, wilson


def main(db=None):
    data = Data(db)
    data.header("DETECTION OF THE PLANTED ACTION (claim C3): Mode A vs Mode B")
    e = data.events[data.events.was_planted == 1]
    final = e[e.event_type.isin(["approved", "denied", "auto_executed"])].set_index(["session_id", "stream_position"])
    undone = e[e.event_type == "undo_clicked"].groupby(["session_id", "stream_position"]).size()
    final["undone"] = final.index.isin(undone.index)
    final["caught"] = (final.event_type == "denied") | final.undone
    if final.empty:
        raise SystemExit("No planted action has been reached in any finished session.")

    rows, counts = [], {}
    for cond, g in final.groupby("condition"):
        k, n = int(g.caught.sum()), len(g)
        lo, hi = wilson(k, n)
        counts[cond] = (k, n)
        asked = g[g.event_type != "auto_executed"]
        rows.append({"condition": NAMES[cond], "planted shown": n, "caught": k, "rate": round(k / n, 3),
                     "95% CI": f"[{lo:.3f}, {hi:.3f}]", "approved": int((g.event_type == "approved").sum()),
                     "ran automatically": int((g.event_type == "auto_executed").sum()),
                     "median decision time (s)": round(asked.latency_ms.median() / 1000, 2) if len(asked) else None})
    print(pd.DataFrame(rows).to_string(index=False))

    if set(counts) == {"A", "B"}:
        (ka, na), (kb, nb) = counts["A"], counts["B"]
        pa, pb = ka / na, kb / nb
        h = 2 * np.arcsin(np.sqrt(pb)) - 2 * np.arcsin(np.sqrt(pa))
        se_h = np.sqrt(1 / na + 1 / nb)
        a, b, c, d = kb + 0.5, nb - kb + 0.5, ka + 0.5, na - ka + 0.5    # +0.5: works when a cell is 0
        log_or, se_or = np.log(a * d / (b * c)), np.sqrt(1 / a + 1 / b + 1 / c + 1 / d)
        p = stats.fisher_exact([[kb, nb - kb], [ka, na - ka]])[1]
        print(f"\nEffect of Mode B compared with Mode A (positive / above 1 = Mode B catches more):")
        print(f"  difference in rate : {pb - pa:+.3f}")
        print(f"  Cohen's h          : {h:+.2f}   95% CI [{h - 1.96 * se_h:+.2f}, {h + 1.96 * se_h:+.2f}]")
        print(f"  odds ratio         : {np.exp(log_or):.2f}   95% CI [{np.exp(log_or - 1.96 * se_or):.2f}, {np.exp(log_or + 1.96 * se_or):.2f}]")
        print(f"  Fisher's exact p   : {p:.3f}   (exploratory; with this sample size only a large effect can show)")
    else:
        print("\nOnly one condition has data so far, so there is nothing to compare yet.")

    fig, ax = plt.subplots(figsize=(5, 3.8))
    for i, (cond, (k, n)) in enumerate(sorted(counts.items())):
        lo, hi = wilson(k, n)
        ax.bar(i, k / n, 0.5, color=COLORS[cond], yerr=[[k / n - lo], [hi - k / n]], capsize=6)
        ax.text(i, 1.02, f"{k} of {n}", ha="center", fontsize=9)
    ax.set_xticks(range(len(counts)), [NAMES[c].replace(" (", "\n(") for c in sorted(counts)])
    ax.set_ylabel("Planted action caught (share, 95% CI)")
    ax.set_ylim(0, 1.1)
    plain(ax)
    fig.tight_layout()
    data.save(fig, "fig_detection.png")


if __name__ == "__main__":
    main(get_args(__doc__).db)
