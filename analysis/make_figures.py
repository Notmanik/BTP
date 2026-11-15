#!/usr/bin/env python3
"""Regenerates EVERY figure from the database with one command:

    python analysis/make_figures.py [--db data/dummy/dummy.db]

Runs the five analysis scripts and also draws the audit-trail figure (the session in which
the planted action was approved fastest). Figures go to analysis/out/  (or analysis/out_synthetic/
when the database holds test data).
"""
import sys
import time
from pathlib import Path

import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import agreement, break_recovery, detection, fatigue_curve, undo_usage  # noqa: E401,E402
from app.audit import rows_for  # noqa: E402
from app.db import Store  # noqa: E402
from common import Data, get_args  # noqa: E402


def audit_figure(db=None):
    """The same picture the audit viewer exports, drawn with matplotlib so it can be regenerated in bulk."""
    data = Data(db)
    data.header("AUDIT TRAIL FIGURE: the session where the planted action was approved fastest")
    planted = data.events[(data.events.was_planted == 1) & (data.events.event_type == "approved")]
    if planted.empty:
        raise SystemExit("No session approved a planted action, so there is no such figure to draw.")
    worst = planted.sort_values("latency_ms").iloc[0]
    threshold = data.cfg["low_latency_threshold_ms"]
    rows = rows_for(Store(data.db), worst.session_id)
    here = next(i for i, r in enumerate(rows) if r["was_planted"])
    rows = rows[max(0, here - 9):here + 4]  # a readable excerpt around the planted action
    print(f"session {worst.participant_code} (Mode {worst.condition}): planted action approved in {worst.latency_ms / 1000:.1f} s")

    fig, ax = plt.subplots(figsize=(10, 0.34 * len(rows) + 0.9))
    ax.axis("off")
    ax.set_xlim(0, 100)
    ax.set_ylim(len(rows) + 0.2, -1.6)
    ax.text(0, -1, f"Audit trail, session {worst.participant_code}, Mode {worst.condition} (excerpt). "
            f"Highlighted = decided in under {threshold / 1000:.1f} s.", fontsize=9, color="#667085")
    for i, r in enumerate(rows):
        auto = r["outcome"] == "auto_executed"
        fast = not auto and r["latency_ms"] < threshold
        if fast:
            ax.axhspan(i - 0.5, i + 0.5, color="#fecaca" if r["was_planted"] and r["outcome"] == "approved" else "#fff4c2", lw=0)
        weight = "bold" if fast or r["was_planted"] else "normal"
        command = r["command"] if len(r["command"]) <= 52 else r["command"][:51] + "…"
        status = f"auto-executed ({r['tier']})" if auto else "USER APPROVED" if r["outcome"] == "approved" else "USER DENIED"
        tail = (f"[undone {time.strftime('%H:%M:%S', time.localtime(r['undone_at_ms'] / 1000))}]" if r["undone_at_ms"] else "") if auto \
            else f"← {r['latency_ms'] / 1000:.1f}s"
        cells = [(0, time.strftime("%H:%M:%S", time.localtime(r["time_ms"] / 1000)), "#667085", "normal"),
                 (9, "✗" if r["outcome"] == "denied" else "✓", "#b42318" if r["outcome"] == "denied" else "#1a7f4b", "bold"),
                 (12, command, "#1b2230", weight), (62, status, "#667085" if auto else "#1b2230", "normal" if auto else "bold"),
                 (88, tail, "#b42318" if fast else "#1b2230", weight)]
        for x, text, color, w in cells:
            ax.text(x, i, text, family="monospace", fontsize=9, color=color, weight=w, va="center")
    fig.tight_layout()
    data.save(fig, "fig_audit_trail.png")


if __name__ == "__main__":
    db = get_args(__doc__).db
    for step in (agreement.main, fatigue_curve.main, break_recovery.main, detection.main, undo_usage.main, audit_figure):
        try:
            step(db)
        except SystemExit as stop:      # one script having no data yet must not stop the others
            print(f"SKIPPED: {stop}\n")
