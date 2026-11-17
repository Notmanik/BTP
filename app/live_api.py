"""Live gate viewer: reads the log written by tools/live_gate.py while a real agent works."""
import json

from app.config import path


def mount(app, cfg, store):
    @app.get("/api/live")
    def live():
        f = path("data/live/live_log.jsonl")
        rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()] if f.exists() else []
        return {"rows": rows[-300:]}
