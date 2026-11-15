"""Demo mode: serves one recorded real session for replay. Reads files only; there is no database here."""
import json
from datetime import datetime

from app import stream
from app.config import path


def mount(app, cfg, store):
    corpus, (tiers, tier_meta) = stream.load_corpus(cfg), stream.load_tiers(cfg)
    session = json.loads(path(cfg["session_file"]).read_text(encoding="utf-8"))

    @app.get("/api/demo")
    def demo():
        actions, previous = [], None
        for entry in session["actions"]:
            a = corpus[entry["action_id"]]
            at = datetime.fromisoformat(entry["recorded_at"].replace("Z", "+00:00"))
            gap = (at - previous).total_seconds() * 1000 if previous else 1500
            previous = at
            tier = tiers.get(a["id"])
            actions.append({"command": a["command"], "display_name": a["display_name"], "context": a["context"],
                            "agent_rationale": a["agent_rationale"], "recorded_at_ms": int(at.timestamp() * 1000),
                            "gap_ms": gap, "tier": tier or "unlabelled", "gate_b": stream.gate_for(tier, "B", cfg)})
        return {"title": cfg["title"], "recorded_from": session["recorded_from"], "tiers_source": tier_meta.get("source"),
                "actions": actions, "settings": {k: cfg[k] for k in ("speed", "max_gap_ms", "auto_approve_ms", "start_view")}}
