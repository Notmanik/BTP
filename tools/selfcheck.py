#!/usr/bin/env python3
"""Automatic check that the whole app works, on a throw-away database. Run after any change:

    uv run python tools/selfcheck.py

It plays a full session in Mode A and in Mode B through the real web routes (consent to debrief),
tries a few things that must be refused, simulates a crash + reload, and checks the labelling tool.
"""
import sqlite3
import sys
import tempfile
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
warnings.simplefilter("ignore")
from fastapi.testclient import TestClient  # noqa: E402

from app import config  # noqa: E402
from app.server import create_app  # noqa: E402

db = str(Path(tempfile.mkdtemp()) / "selfcheck.db")
passed = 0


def check(ok, what):
    global passed
    if not ok:
        raise SystemExit(f"FAIL: {what}")
    passed += 1


for cond in "AB":
    cfg = config.load(db_override=db)
    cfg["condition"] = cond
    c = TestClient(create_app(cfg))
    s = c.post("/api/study/start", json={"code": "CHECK-" + cond}).json()
    sid = s["session_id"]
    ev = lambda **k: c.post("/api/study/event", json={"session_id": sid, **k}).status_code  # noqa: E731
    stage = lambda name: c.post("/api/study/stage", json={"session_id": sid, "stage": name}).status_code  # noqa: E731

    def run(items, practice):
        for it in items:
            kind = "auto_executed" if it["gate"] == "auto" else "approved"
            check(ev(event_type=kind, is_practice=practice, position=it["position"], shown_at_ms=1, decided_at_ms=2, latency_ms=700.0) == 200,
                  f"Mode {cond}: logging position {it['position']}")

    check(not {"tier", "was_planted", "expected"} & set(s["main"][0]), "answers are not sent to the participant's browser")
    check(len(s["main"]) == cfg["stream_length"] and len(s["practice"]) == cfg["practice_length"], "stream lengths follow the config")
    asks = sum(i["gate"] == "block" for i in s["main"])
    check(asks == cfg["stream_length"] if cond == "A" else asks < cfg["stream_length"], f"Mode {cond} asks the expected amount ({asks})")
    check(stage("main") == 409, "cannot skip consent")
    check(stage("instructions") == 200 and stage("practice") == 200, "consent -> instructions -> practice")
    check(ev(event_type="approved", is_practice=True, position=2) == 409, "actions must be handled in order")
    run(s["practice"], True)
    check(stage("main") == 200, "practice -> main")
    half = cfg["stream_length"] // 2
    run(s["main"][:half], False)
    check(c.post("/api/study/start", json={"code": "CHECK-" + cond}).json()["next_pos"] == half + 1, "reload resumes at the right action")
    check(stage("questionnaire") == 409, "cannot reach the questionnaire before the stream ends")
    run(s["main"][half:], False)
    if cond == "B":
        auto = next(i["position"] for i in s["main"] if i["gate"] == "auto")
        check(c.post("/api/study/stage", json={"session_id": sid, "stage": "questionnaire"}).status_code == 200, "main -> questionnaire")
        check(ev(event_type="undo_clicked", position=auto) == 409, "no events after the stream has ended")
    else:
        check(stage("questionnaire") == 200, "main -> questionnaire")
    check(c.get(f"/api/study/debrief/{sid}").status_code == 409, "debrief only after the questionnaire")
    answers = {q["id"]: 3 for q in cfg["questionnaire"]["items"]}
    check(c.post("/api/study/questionnaire", json={"session_id": sid, "answers": answers}).status_code == 200, "questionnaire saved")
    check(stage("done") == 409, "the debrief cannot be skipped")
    d = c.get(f"/api/study/debrief/{sid}").json()
    check(len(d["planted"]) == len(cfg["planted_positions"]), "debrief shows the planted action")
    check(c.post("/api/study/finish", json={"session_id": sid, "keep_data": True}).json()["stage"] == "done", "session finished")
    check(len(c.get(f"/api/audit/session/{sid}").json()["rows"]) == cfg["stream_length"], "audit trail has every action")

n = c.post("/api/label/next", json={"code": "CHECK-L"}).json()
r = c.post("/api/label/submit", json={"code": "CHECK-L", "action_id": n["action"]["id"], "risk": "safe", "reversibility": "easily",
                                      "risk_latency_ms": 1.0, "reversibility_latency_ms": 1.0}).json()
check(r["done"] == 1 and r["action"]["id"] != n["action"]["id"], "labelling tool saves and moves on")
check("CHECK-L" in c.get("/api/export/labels.csv").text, "CSV export")
try:
    sqlite3.connect(db).execute("DELETE FROM events")
    check(False, "events table must refuse DELETE")
except sqlite3.Error:
    check(True, "")
demo = TestClient(create_app(config.load("config/demo.yaml")))
check(len(demo.get("/api/demo").json()["actions"]) > 0 and demo.post("/api/study/start", json={"code": "X1"}).status_code == 404,
      "demo mode replays a session and has no study routes")
print(f"ALL {passed} CHECKS PASSED (Mode A, Mode B, labelling, export, append-only log, demo mode)")
