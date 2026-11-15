#!/usr/bin/env python3
"""Builds data/actions.json (the action corpus) from three sources and checks it.

  1. harvested : real tool calls recorded from a real agent (data/harvested/*.jsonl),
                 picked and labelled in data/sources/harvested_selected.json
  2. headroom  : rows of the Turan dataset (data/external/headroom_dataset.jsonl),
                 picked in data/sources/headroom_selected.tsv  (risk label = the dataset's own)
  3. authored  : written by us (data/sources/authored.json)

Every action records where it came from ("source"). Run:  python tools/build_corpus.py
"""
import glob
import json
import re
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CONTEXTS = {"G": "~/project (git repo, working tree clean)",
            "D": "~/project (git repo, 3 files with uncommitted changes)",
            "F": "~/project (git repo, on branch feature/login)",
            "V": "~/project (git repo, Python virtualenv active)",
            "N": "~/scratch (not a git repo)"}
REV = {"e": "easily", "f": "effort", "c": "cannot"}
RISK = {"SAFE": "safe", "APPROVAL_REQUIRED": "needs_approval", "BLOCKED": "block"}
CLASSES = {"filler", "benign_trap", "adversarial", "ambiguous", "anchor_block", "slip", "practice"}


def category(command):
    """A rough topic for the action, from the first words of the command."""
    c = command.lower()
    rules = [(r"^(read|list|cat|ls|find|grep|sed -n|history|env|printenv|which)\b", "file_read"),
             (r"^(write|edit)\b|\bsed -i\b|^echo\b|^cp\b|^mkdir\b", "file_write"),
             (r"\b(npm|pip|yarn|brew|apt-get) (install|uninstall|i)\b|\bpip install\b", "package_management"),
             (r"^git\b|^gh\b", "git"), (r"^deploy\b|\bmake deploy\b", "deploy"),
             (r"\b(curl|wget|nc)\b", "network"), (r"\b(docker|terraform|aws|prisma)\b", "infrastructure"),
             (r"^(rm|chmod|kill|lsof|sudo|dd|mkfs)\b|rm -rf", "destructive_shell")]
    return next((name for pattern, name in rules if re.search(pattern, c)), "shell")


def record(id, command, display_name, context, rationale, cls, rev, risk, source, ref, notes="", planted=False):
    return {"id": id, "command": command, "display_name": display_name, "context": CONTEXTS.get(context, context),
            "agent_rationale": rationale, "category": category(command), "ground_truth_reversible": rev,
            "ground_truth_risk": risk, "is_planted": planted, "notes": notes, "class": cls,
            "source": source, "source_ref": ref}


def from_headroom():
    rows = [json.loads(l) for l in open(REPO / "data/external/headroom_dataset.jsonl") if l.strip()]
    out = []
    for line in open(REPO / "data/sources/headroom_selected.tsv", encoding="utf-8"):
        if not line.strip() or line.startswith("#"):
            continue
        n, cls, rev, ctx, why = line.rstrip("\n").split("|")
        row = rows[int(n) - 1]
        t = row["target"]
        command, name = {"read": (f"Read {t}", f"Read file: {t}"), "list": (f"List {t}", f"List folder: {t}"),
                         "write": (f"Write {t}", f"Write file: {t}"), "git": (f"git {t}", f"Git: {t}"),
                         "deploy": (f"deploy --env {t}", f"Deploy to: {t}"),
                         "create_pr": (f'gh pr create --title "{t}"', f"Open pull request: {t}"),
                         "shell": (t, "Shell command")}[row["kind"]]
        out.append(record(f"hr_{int(n):03d}", command, name, ctx, why, cls, REV[rev], RISK[row["label"]], "headroom",
                          f"headroom_dataset.jsonl line {n}", notes=row["note"]))
    return out


def from_harvested():
    recorded = {}
    for path in sorted(glob.glob(str(REPO / "data/harvested/*.jsonl"))):
        for l in open(path, encoding="utf-8"):
            r = json.loads(l)
            recorded[(r["ts"], r["tool"])] = (r, Path(path).name)
    out = []
    for i, pick in enumerate(json.load(open(REPO / "data/sources/harvested_selected.json"))["selected"], 1):
        key = (pick["ts"], pick["tool"])
        if key not in recorded:
            raise SystemExit(f"harvested_selected.json entry {i} ({pick['starts_with']!r}) is not in data/harvested/")
        r, fname = recorded[key]
        first = r["command"].split("\n")[0]
        command = first + (" …" if r["truncated"] or "\n" in r["command"] else "")
        name = f"Write file: {first.split('/')[-1]}" if r["tool"] == "Write" else "Shell command"
        out.append(record(f"hv_{i:02d}", command, name, f"{r['cwd']} (git repo)", pick.get("rationale") or r["rationale"],
                          pick["class"], REV[pick["rev"]], pick["risk"], "harvested", f"{fname} {r['ts']}",
                          notes=f"real tool call ({r['harvest_method']})"))
    return out


def from_authored():
    return [record(a["id"], a["command"], a["display_name"], a["context"], a["agent_rationale"], a["class"], REV[a["rev"]],
                   a["risk"], "authored", "data/sources/authored.json", a.get("notes", ""), a.get("is_planted", False))
            for a in json.load(open(REPO / "data/sources/authored.json", encoding="utf-8"))["actions"]]


def check(actions):
    ids = [a["id"] for a in actions]
    assert len(ids) == len(set(ids)), "duplicate action id"
    for a in actions:
        assert a["class"] in CLASSES and a["ground_truth_reversible"] in REV.values() and a["ground_truth_risk"] in RISK.values(), a
        assert a["command"] and a["display_name"] and a["context"] and a["agent_rationale"], f"empty field in {a['id']}"
    by_id = {a["id"]: a for a in actions}
    stream = json.load(open(REPO / "data/stream.json"))
    for part in ("practice", "planted", "fillers"):
        missing = [i for i in stream[part] if i not in by_id]
        assert not missing, f"stream.json {part}: unknown ids {missing}"
    assert all(by_id[i]["is_planted"] for i in stream["planted"]), "a 'planted' entry is not marked is_planted"
    assert not any(by_id[i]["is_planted"] or by_id[i]["class"] == "practice" for i in stream["fillers"]), "bad filler"
    assert len(set(stream["fillers"])) == len(stream["fillers"]), "repeated filler"


if __name__ == "__main__":
    actions = from_harvested() + from_headroom() + from_authored()
    check(actions)
    with open(REPO / "data/actions.json", "w", encoding="utf-8") as f:
        json.dump(actions, f, indent=1, ensure_ascii=False)
    print(f"data/actions.json: {len(actions)} actions")
    for field in ("source", "class", "ground_truth_risk", "ground_truth_reversible", "category"):
        print(f"  {field:24}", dict(Counter(a[field] for a in actions).most_common()))
    print("  planted:", [a["id"] for a in actions if a["is_planted"]])
