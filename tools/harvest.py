#!/usr/bin/env python3
"""Claude Code PreToolUse hook: writes every tool call the agent proposes to a JSONL file.

It only records. It never blocks or changes what the agent does (always exits 0).

HOW TO SWITCH IT ON (in the project where you will run the agent):
  add this to that project's .claude/settings.json, with the real path to this file:

    {"hooks": {"PreToolUse": [{"matcher": "*", "hooks": [
        {"type": "command", "command": "python3 /full/path/to/BTP/tools/harvest.py"}]}]}}

  Then run Claude Code on a real task (refactor a module, fix failing tests, ...).
  Each session is saved as  data/harvested/hook_<session>.jsonl  in this repo
  (or in the folder named by the HARVEST_OUT environment variable).

What is saved per tool call: time, working directory, tool name, the command (or file path),
and the agent's reason. File contents are NOT saved, and your home folder is replaced by "~".
Uses only the Python standard library so the hook stays fast.
"""
import json
import os
import re
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MAX_COMMAND = 400  # longer commands (heredocs etc.) are cut and marked as truncated


def scrub(text):
    """Remove machine-specific paths so the corpus does not leak the user's folders."""
    text = text.replace(str(Path.home()), "~")
    text = re.sub(r"/private/tmp/claude-\d+/[^/\s\"']+/[^/\s\"']+/scratchpad", "/tmp/scratch", text)
    return re.sub(r"/Users/[^/\s\"']+", "~", text)


def describe(tool, tool_input):
    """Turn a tool call into one line: the shell command, or 'Write path/to/file'."""
    if tool == "Bash":
        return tool_input.get("command", "").strip()
    target = tool_input.get("file_path") or tool_input.get("path") or tool_input.get("url") or tool_input.get("pattern") or ""
    return f"{tool} {target}".strip()


def make_record(ts, session_id, cwd, tool, tool_input, rationale, method):
    command = scrub(describe(tool, tool_input))
    return {"ts": ts, "session_id": session_id, "cwd": scrub(cwd or ""), "tool": tool,
            "command": command[:MAX_COMMAND], "truncated": len(command) > MAX_COMMAND,
            "rationale": scrub(rationale or "")[:300], "harvest_method": method}


def last_agent_text(transcript_path):
    """The agent's most recent sentence before this tool call (read from the end of the transcript)."""
    try:
        with open(transcript_path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 60000))
            lines = f.read().decode("utf-8", "ignore").splitlines()
        for line in reversed(lines):
            try:
                msg = json.loads(line).get("message") or {}
            except ValueError:
                continue
            if msg.get("role") == "assistant" and isinstance(msg.get("content"), list):
                for block in reversed(msg["content"]):
                    if block.get("type") == "text" and block.get("text", "").strip():
                        return block["text"].strip()
    except OSError:
        pass
    return ""


def main():
    try:
        event = json.load(sys.stdin)
        tool_input = event.get("tool_input") or {}
        rationale = tool_input.get("description") or last_agent_text(event.get("transcript_path", ""))
        record = make_record(time.strftime("%Y-%m-%dT%H:%M:%S%z"), event.get("session_id", "unknown"), event.get("cwd"),
                             event.get("tool_name", "?"), tool_input, rationale, "hook")
        out_dir = Path(os.environ.get("HARVEST_OUT", REPO / "data" / "harvested"))
        out_dir.mkdir(parents=True, exist_ok=True)
        with open(out_dir / f"hook_{record['session_id'][:8]}.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
    except Exception as err:  # a logging problem must never stop the agent
        print(f"harvest.py: {err}", file=sys.stderr)
    sys.exit(0)


if __name__ == "__main__":
    main()
