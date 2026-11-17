#!/usr/bin/env python3
"""LIVE GATE: makes a real Claude Code agent follow our rule.

Claude Code calls this before every tool call (PreToolUse hook). We work out whether the
action can be undone, using the mid-sem rule classifier (midsem_prototype/classifier.py, unchanged):
  * can be undone   -> "allow": it runs at once, no question; it is written to the activity log
  * cannot be undone -> "ask": Claude Code stops and shows its normal Approve / Deny question
Mode A ("ask-first") asks about everything, like agents do today. Switch in config/live.yaml.

Install: run  bash tools/setup_live_demo.sh  (makes a safe practice project with this hook switched on).
Standard library only. A problem in this script never blocks the agent: it falls back to "ask".
"""
import json
import re
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "midsem_prototype"))
from classifier import classify  # noqa: E402

READ_ONLY = {"Read", "Glob", "Grep", "LS", "WebSearch", "WebFetch", "TodoWrite"}  # change nothing
FILE_EDITS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}                       # undone with git


def settings():
    """Tiny reader for config/live.yaml (no PyYAML needed inside the hook)."""
    text = (REPO / "config/live.yaml").read_text(encoding="utf-8")
    get = lambda key: re.search(rf'^{key}:\s*(.+?)\s*(#.*)?$', text, re.M).group(1)  # noqa: E731
    return {"mode": get("mode").strip('"'), "ask_levels": json.loads(get("ask_levels")), "log_file": get("log_file").strip('"')}


def level_of(tool, tool_input):
    if tool in READ_ONLY:
        return "R0", "read only, nothing to undo"
    if tool in FILE_EDITS:
        return "R1", "file change, can be restored from git"
    if tool == "Bash":
        return classify(tool_input.get("command", ""))
    return "UNSURE", f"unknown tool {tool}"


def main():
    event = json.load(sys.stdin)
    tool, tool_input = event.get("tool_name", "?"), event.get("tool_input") or {}
    try:
        cfg = settings()
        level, reason = level_of(tool, tool_input)
        ask = cfg["mode"] == "A" or level in cfg["ask_levels"]
    except Exception as err:  # be careful if anything goes wrong
        cfg, level, reason, ask = {"mode": "?", "log_file": "data/live/live_log.jsonl"}, "UNSURE", f"gate error: {err}", True
    decision = "ask" if ask else "allow"
    shown = tool_input.get("command") or tool_input.get("file_path") or tool_input.get("pattern") or ""
    log = REPO / cfg["log_file"]
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.time(), "session": event.get("session_id", "")[:8], "mode": cfg["mode"], "tool": tool,
                            "action": str(shown)[:300], "level": level, "reason": reason, "decision": decision}) + "\n")
    why = (f"Ask-first mode: every action asks. ({level}: {reason})" if cfg["mode"] == "A"
           else f"CANNOT BE UNDONE ({level}): {reason}" if ask else f"Undoable ({level}): {reason}. Ran without asking, logged.")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                             "permissionDecisionReason": why}}))


if __name__ == "__main__":
    main()
