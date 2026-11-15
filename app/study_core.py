"""Rules of a study session: creating it, logging events, moving between screens.

Used by the web routes (app/study_api.py) and by tools/make_dummy_data.py, so that
test data goes through exactly the same code path as a real participant.
"""
import json
import uuid

from app import stream
from app.db import now_ms

STAGES = ["consent", "instructions", "practice", "main", "questionnaire", "debrief", "done"]
DECISIONS = {"approved": "approve", "denied": "deny", "auto_executed": "auto"}
EVENT_TYPES = {"shown", "approved", "denied", "auto_executed", "undo_clicked", "break_start", "break_end",
               "session_start", "session_end",
               # extra types for the protocol screens (not in the original list, added for a complete record)
               "consent_accepted", "debrief_shown", "consent_reconfirmed", "consent_withdrawn"}


class StudyError(Exception):
    pass


def pick_condition(store, cfg):
    if cfg["condition"] != "alternate":
        return cfg["condition"]
    counts = {r["condition"]: r["n"] for r in store.rows(
        "SELECT condition, COUNT(*) n FROM sessions WHERE data_kept IS NOT 0 GROUP BY condition")}
    return "A" if counts.get("A", 0) <= counts.get("B", 0) else "B"


def get_session(store, session_id):
    s = store.one("SELECT * FROM sessions WHERE session_id = ?", (session_id,))
    if not s:
        raise StudyError("unknown session")
    s["stream"] = json.loads(s["stream_json"])
    return s


def start_or_resume(store, cfg, code, started_at_ms=None):
    """One participant code = one session. The same code again resumes it."""
    found = store.one("SELECT session_id FROM sessions WHERE participant_code = ?", (code,))
    if found:
        return get_session(store, found["session_id"])
    condition = pick_condition(store, cfg)
    session_id = uuid.uuid4().hex[:12]
    snapshot = {k: v for k, v in cfg.items() if not k.startswith("_")}  # the exact settings this person got
    store.write("INSERT INTO sessions (session_id, participant_code, condition, stage, started_at_ms, config_json, stream_json)"
                " VALUES (?,?,?,?,?,?,?)", (session_id, code, condition, "consent", started_at_ms or now_ms(),
                                            json.dumps(snapshot), json.dumps(stream.build(cfg, condition))))
    session = get_session(store, session_id)
    record(store, session, "session_start")
    return session


def record(store, session, event_type, is_practice=False, position=None, shown_at_ms=None, decided_at_ms=None,
           latency_ms=None, undo_latency_ms=None, mouse_path=None):
    """Append one event. The server fills in tier, planted flag and post-break flag itself."""
    if event_type not in EVENT_TYPES:
        raise StudyError(f"unknown event type {event_type}")
    cfg = json.loads(session["config_json"])
    item = None
    if position is not None:
        items = session["stream"]["practice" if is_practice else "main"]
        if not 1 <= position <= len(items):
            raise StudyError("position outside the stream")
        item = items[position - 1]
    pointer = "practice_pos" if is_practice else "next_pos"

    if event_type in DECISIONS:
        if item is None or (item["gate"] == "auto") != (event_type == "auto_executed"):
            raise StudyError("this event does not fit the action's gate")
        if position < session[pointer]:
            return {"duplicate": True}  # a retry of a click we already saved
        if position > session[pointer]:
            raise StudyError("actions must be handled in order")
    if event_type == "undo_clicked" and (item is None or item["gate"] != "auto"):
        raise StudyError("only auto-executed actions can be undone")

    brk = cfg["break"]
    post_break = int(bool(item and not is_practice and brk["enabled"] and position > brk["after_position"]))
    store.log_event(
        session_id=session["session_id"], participant_code=session["participant_code"], condition=session["condition"],
        event_type=event_type, action_id=item and item["action_id"], stream_position=position, shown_at_ms=shown_at_ms,
        decided_at_ms=decided_at_ms, latency_ms=latency_ms, decision=DECISIONS.get(event_type),
        tier=item and item["tier"], was_planted=int(item["was_planted"]) if item else None,
        undo_clicked=int(event_type == "undo_clicked"), undo_latency_ms=undo_latency_ms, post_break=post_break,
        mouse_path_json=json.dumps(mouse_path) if mouse_path else None, is_practice=int(is_practice))

    if event_type in DECISIONS:
        store.write(f"UPDATE sessions SET {pointer} = ? WHERE session_id = ?", (position + 1, session["session_id"]))
        session[pointer] = position + 1
    if event_type == "break_end":
        store.write("UPDATE sessions SET break_done = 1 WHERE session_id = ?", (session["session_id"],))
        session["break_done"] = 1
    return {"ok": True}


def advance(store, session, stage):
    """Move to the next screen. Only one step forward is allowed, and only when the current screen is finished."""
    now, nxt = STAGES.index(session["stage"]), STAGES.index(stage)
    stream_ = session["stream"]
    blocked = (nxt != now + 1 or stage == "done"
               or (stage == "main" and session["practice_pos"] <= len(stream_["practice"]))
               or (stage == "questionnaire" and session["next_pos"] <= len(stream_["main"]))
               or (stage == "debrief" and not store.one("SELECT 1 FROM questionnaire WHERE session_id = ?", (session["session_id"],))))
    if blocked:
        raise StudyError(f"cannot go from {session['stage']} to {stage} yet")
    store.write("UPDATE sessions SET stage = ? WHERE session_id = ?", (stage, session["session_id"]))
    session["stage"] = stage
    if stage == "instructions":
        record(store, session, "consent_accepted")
    if stage == "debrief":
        record(store, session, "debrief_shown")


def save_questionnaire(store, session, answers, free_text, at_ms=None):
    if session["stage"] != "questionnaire":
        raise StudyError("not at the questionnaire")
    store.write("INSERT OR REPLACE INTO questionnaire VALUES (?,?,?,?,?)",
                (session["session_id"], session["participant_code"], json.dumps(answers), free_text, at_ms or now_ms()))
    advance(store, session, "debrief")


def finish(store, session, keep_data, at_ms=None):
    """The last click of the debrief: the participant confirms or withdraws consent. Only this ends a session."""
    if session["stage"] != "debrief":
        raise StudyError("the debrief has not been reached")
    record(store, session, "consent_reconfirmed" if keep_data else "consent_withdrawn")
    record(store, session, "session_end")
    store.write("UPDATE sessions SET stage = 'done', data_kept = ?, ended_at_ms = ? WHERE session_id = ?",
                (int(keep_data), at_ms or now_ms(), session["session_id"]))
    session["stage"] = "done"
