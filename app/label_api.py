"""Phase 1 labelling tool: one action at a time, risk first, then reversibility."""
import random
import re

from fastapi import HTTPException
from pydantic import BaseModel

from app import stream
from app.db import now_ms

CODE = re.compile(r"^[A-Za-z0-9_-]{2,32}$")
SHOWN = ("id", "command", "display_name", "context", "agent_rationale")  # never send our own labels to the browser


class Who(BaseModel):
    code: str


class Label(Who):
    action_id: str
    risk: str
    reversibility: str
    risk_latency_ms: float
    reversibility_latency_ms: float


def mount(app, cfg, store):
    corpus = stream.load_corpus(cfg)
    lab = cfg["labeling"]
    risk_ok = {o["value"] for o in lab["risk_options"]}
    rev_ok = {o["value"] for o in lab["reversibility_options"]}

    def order_for(code):
        """Each labeller gets their own shuffled order, the same every time they come back."""
        ids = sorted(corpus)
        random.Random(f"label-order:{code}").shuffle(ids)
        return ids

    def state(code):
        if not CODE.match(code):
            raise HTTPException(400, "bad participant code")
        done = {r["action_id"] for r in store.rows("SELECT action_id FROM labels WHERE participant_code = ?", (code,))}
        todo = [i for i in order_for(code) if i not in done]
        action = {k: corpus[todo[0]][k] for k in SHOWN} if todo else None
        return {"total": len(corpus), "done": len(done), "action": action, "labeling": lab}

    @app.post("/api/label/next")
    def label_next(who: Who):
        return state(who.code)

    @app.post("/api/label/submit")
    def label_submit(l: Label):
        if l.action_id not in corpus or l.risk not in risk_ok or l.reversibility not in rev_ok:
            raise HTTPException(400, "bad label")
        if not CODE.match(l.code):
            raise HTTPException(400, "bad participant code")
        store.write("INSERT OR IGNORE INTO labels (participant_code, action_id, risk_label, reversibility_label, latency_ms,"
                    " risk_latency_ms, reversibility_latency_ms, labelled_at_ms) VALUES (?,?,?,?,?,?,?,?)",
                    (l.code, l.action_id, l.risk, l.reversibility, l.risk_latency_ms + l.reversibility_latency_ms,
                     l.risk_latency_ms, l.reversibility_latency_ms, now_ms()))
        return state(l.code)
