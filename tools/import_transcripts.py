#!/usr/bin/env python3
"""Harvest tool calls from Claude Code transcripts that ALREADY exist on this machine.

Claude Code saves every session under ~/.claude/projects/<project>/<session>.jsonl.
This script reads one or more of those files and writes the same JSONL format as the
live hook (tools/harvest.py), so real past sessions can be used without re-running them.

    python tools/import_transcripts.py ~/.claude/projects/-Users-me-BTP/<session>.jsonl

Output: data/harvested/transcript_<session>.jsonl   (file contents are not copied, paths are scrubbed)
"""
import json
import sys
from pathlib import Path

from harvest import REPO, make_record

TOOLS = {"Bash", "Write", "Edit", "Read"}  # the tool calls that act on the machine


def import_one(transcript):
    records = []
    for line in open(transcript, encoding="utf-8"):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        content = (row.get("message") or {}).get("content")
        if row.get("type") != "assistant" or not isinstance(content, list):
            continue
        said = ""  # the agent's text just before the tool call = its reason
        for block in content:
            if block.get("type") == "text":
                said = block.get("text", "").strip()
            elif block.get("type") == "tool_use" and block.get("name") in TOOLS:
                tool_input = block.get("input") or {}
                records.append(make_record(row.get("timestamp"), row.get("sessionId", Path(transcript).stem), row.get("cwd"),
                                           block["name"], tool_input, tool_input.get("description") or said, "transcript"))
    out = REPO / "data" / "harvested" / f"transcript_{Path(transcript).stem[:8]}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(r) + "\n" for r in records)
    print(f"{out.relative_to(REPO)}: {len(records)} tool calls")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    for transcript in sys.argv[1:]:
        import_one(transcript)
