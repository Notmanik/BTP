"""Audit trail: turns the raw events of one session into one readable row per action."""
import json

from fastapi import HTTPException


def rows_for(store, session_id):
    events = store.rows("SELECT * FROM events WHERE session_id = ? AND is_practice = 0 ORDER BY id", (session_id,))
    session = store.one("SELECT stream_json FROM sessions WHERE session_id = ?", (session_id,))
    commands = {i["position"]: i["command"] for i in json.loads(session["stream_json"])["main"]}
    rows = {}
    for e in events:
        pos = e["stream_position"]
        if e["event_type"] in ("approved", "denied", "auto_executed"):
            rows[pos] = {"position": pos, "action_id": e["action_id"], "command": commands[pos],
                         "outcome": e["event_type"], "time_ms": e["decided_at_ms"] or e["shown_at_ms"] or e["server_ts_ms"],
                         "latency_ms": e["latency_ms"], "tier": e["tier"], "was_planted": bool(e["was_planted"]),
                         "post_break": bool(e["post_break"]), "undone_at_ms": None, "undo_latency_ms": None}
        elif e["event_type"] == "undo_clicked" and pos in rows and rows[pos]["undone_at_ms"] is None:
            rows[pos]["undone_at_ms"] = e["decided_at_ms"] or e["server_ts_ms"]
            rows[pos]["undo_latency_ms"] = e["undo_latency_ms"]
    return [rows[p] for p in sorted(rows)]


def mount(app, cfg, store):
    @app.get("/api/audit/sessions")
    def sessions():
        return {"sessions": store.rows(
            "SELECT s.session_id, s.participant_code, s.condition, s.stage, s.started_at_ms, s.data_kept,"
            " (SELECT COUNT(*) FROM events e WHERE e.session_id = s.session_id AND e.is_practice = 0"
            "   AND e.event_type IN ('approved','denied','auto_executed')) AS actions_done"
            " FROM sessions s ORDER BY s.started_at_ms DESC")}

    @app.get("/api/audit/session/{session_id}")
    def session(session_id: str):
        s = store.one("SELECT session_id, participant_code, condition, stage, started_at_ms, data_kept FROM sessions"
                      " WHERE session_id = ?", (session_id,))
        if not s:
            raise HTTPException(404, "unknown session")
        return {"session": s, "rows": rows_for(store, session_id),
                "threshold_ms": cfg["low_latency_threshold_ms"], "synthetic": store.is_synthetic()}
