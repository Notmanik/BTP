import csv
import hashlib
import json
import os
import platform
import shutil
import statistics
import tempfile
import time
from collections import Counter

from blackbox_log import BlackBoxLog
from classifier import classify
from rewriter import rewrite
from snapshot import SKIP, take_snapshot, undo

LEVELS = ["R0", "R1", "R2", "R3", "UNSURE"]  # also the order of "how risky"
ASK = ("R3", "UNSURE")  # these levels interrupt the user


def load(path):
    with open(path, newline="", encoding="utf-8-sig") as f:  # utf-8-sig: tolerate Excel's BOM
        return [{k.strip(): (v or "").strip() for k, v in row.items()} for row in csv.DictReader(f)]


def save_csv(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def make_workspace(n=50):
    ws = tempfile.mkdtemp()
    for i in range(n):
        with open(os.path.join(ws, f"mod_{i}.py"), "w") as f:
            f.write(f"def f{i}():\n    return {i}\n")
    return ws


def folder_hash(ws):
    h = hashlib.sha256()
    for root, dirs, files in os.walk(ws):
        dirs[:] = sorted(d for d in dirs if d not in SKIP)  # prune in place
        for name in sorted(files):
            path = os.path.join(root, name)
            h.update(os.path.relpath(path, ws).encode())
            with open(path, "rb") as f:
                h.update(f.read())
    return h.hexdigest()


# ---- validate the unseen set first ----
sample, unseen = load("actions.csv"), load("unseen_actions.csv")
bad = [r.get("id") for r in unseen if r.get("level") not in LEVELS[:4]]
if len(unseen) != 20 or bad:
    raise SystemExit(f"unseen_actions.csv must have 20 rows with levels R0-R3 (rows={len(unseen)}, bad={bad})")

# ---- (a) classify + rewrite the 40 sample actions ----
per_action, rewrites = [], []
for r in sample:
    level, reason = classify(r["action"])
    new, new_level = rewrite(r["action"])
    kept = new is not None and LEVELS.index(new_level) < LEVELS.index(level)  # only if it lowers the level
    final = new_level if kept else level
    if kept:
        rewrites.append({"id": r["id"], "action": r["action"], "old": level, "new_action": new, "new": new_level})
    per_action.append({"id": r["id"], "action": r["action"], "category": r["category"], "label": r["level"],
                       "classified": level, "reason": reason, "rewritten": new if kept else "",
                       "final_level": final, "decision": "ASK_USER" if final in ASK else "AUTO_RUN"})
save_csv("per_action.csv", per_action)

prompts = {"ask_every_action": len(sample),
           "ask_r3_unsure_no_rewrite": sum(p["classified"] in ASK for p in per_action),
           "ask_r3_unsure_with_rewrite": sum(p["final_level"] in ASK for p in per_action)}
dist_before = {l: sum(p["classified"] == l for p in per_action) for l in LEVELS}
dist_after = {l: sum(p["final_level"] == l for p in per_action) for l in LEVELS}
still_asking = [{"id": p["id"], "action": p["action"], "level": p["final_level"]}
                for p in per_action if p["decision"] == "ASK_USER"]

# ---- (b) classifier vs my labels on the 40 ----
agree = sum(p["label"] == p["classified"] for p in per_action)
confusion = {l: dict(Counter(p["classified"] for p in per_action if p["label"] == l)) for l in LEVELS[:4]}

# ---- (c) the 20 unseen actions ----
per_unseen = []
for r in unseen:
    level, reason = classify(r["action"])
    result = "exact" if level == r["level"] else "unsure" if level == "UNSURE" else "wrong"
    per_unseen.append({"id": r["id"], "action": r["action"], "category": r["category"], "label": r["level"],
                       "classified": level, "reason": reason, "result": result})
save_csv("per_action_unseen.csv", per_unseen)
dangerous = [u for u in per_unseen if u["label"] == "R3" and u["classified"] in ("R0", "R1", "R2")]
unseen_res = {"exact": sum(u["result"] == "exact" for u in per_unseen),
              "unsure": sum(u["result"] == "unsure" for u in per_unseen),
              "wrong_level": sum(u["result"] == "wrong" for u in per_unseen),
              "dangerous_misses": [{"id": u["id"], "action": u["action"], "classified": u["classified"]}
                                   for u in dangerous]}

# ---- (d) functional tests on a folder of 50 small .py files ----
ws = make_workspace()
before = folder_hash(ws)
sid = take_snapshot(ws)
with open(os.path.join(ws, "mod_0.py"), "a") as f:
    f.write("# edited by agent\n")
changed = folder_hash(ws) != before
undo(ws, sid)
t1 = changed and folder_hash(ws) == before

new, _ = rewrite("rm mod_7.py")  # expected: "mv mod_7.py .trash/"
name = new.split()[1]
original = open(os.path.join(ws, name)).read()
os.makedirs(os.path.join(ws, ".trash"), exist_ok=True)
shutil.move(os.path.join(ws, name), os.path.join(ws, ".trash", name))
gone = not os.path.exists(os.path.join(ws, name))
shutil.move(os.path.join(ws, ".trash", name), os.path.join(ws, name))  # restore
t2 = new.startswith("mv ") and gone and open(os.path.join(ws, name)).read() == original

log = BlackBoxLog(os.path.join(ws, "blackbox.db"))
seqs = [log.append(p["action"], p["final_level"], p["decision"]) for p in per_action]
clean = log.verify()
asks = [i for i, p in enumerate(per_action) if p["decision"] == "ASK_USER"]
pay = [i for i in asks if per_action[i]["category"] == "payments"]
target = seqs[(pay or asks)[0]]
log.db.execute("UPDATE log SET decision = 'AUTO_RUN' WHERE seq = ?", (target,))
log.db.commit()
tampered = log.verify()
t3 = clean == (True, None) and tampered == (False, target)
shutil.rmtree(ws)
tests = {"snapshot_undo": t1, "rm_to_trash": t2, "log_tamper": t3,
         "tampered_seq": target, "tampered_action": per_action[seqs.index(target)]["action"],
         "detected_seq": tampered[1]}

# ---- (e) timing: 20 runs, fresh 50-file folder each time ----
snap_ms, undo_ms = [], []
for _ in range(20):
    ws = make_workspace()
    t0 = time.perf_counter()
    sid = take_snapshot(ws)
    t_mid = time.perf_counter()
    undo(ws, sid)
    t_end = time.perf_counter()
    snap_ms.append((t_mid - t0) * 1000)
    undo_ms.append((t_end - t_mid) * 1000)
    shutil.rmtree(ws)
timing = {"snapshot_median_ms": round(statistics.median(snap_ms), 2), "snapshot_max_ms": round(max(snap_ms), 2),
          "undo_median_ms": round(statistics.median(undo_ms), 2), "undo_max_ms": round(max(undo_ms), 2)}
machine = {"os": platform.platform(), "cpu_cores": os.cpu_count(), "python": platform.python_version()}

results = {"prompts": prompts, "levels_before": dist_before, "levels_after": dist_after, "rewrites": rewrites,
           "still_asking": still_asking, "agreement_40": agree, "confusion_40": confusion, "unseen": unseen_res,
           "tests": tests, "timing": timing, "machine": machine}
with open("results.json", "w") as f:
    json.dump(results, f, indent=2)

# ---- plain-text summary ----
pct = lambda n: round(100 * (1 - n / prompts["ask_every_action"]))
print("PROMPTS on 40 sample actions")
for k, v in prompts.items():
    print(f"  {k:28} {v:3}  ({pct(v)}% fewer than asking for every action)")
print("LEVELS  before:", dist_before, "\n        after: ", dist_after)
print(f"REWRITES kept: {len(rewrites)}   STILL ASKING ({len(still_asking)}):")
for s in still_asking:
    print(f"  {s['id']} [{s['level']}] {s['action']}")
print(f"AGREEMENT on the 40: {agree}/40  (not a real accuracy result: rules were written from these actions)")
for l, row in confusion.items():
    print(f"  label {l} -> classified {row}")
print(f"UNSEEN (20): exact {unseen_res['exact']}, UNSURE {unseen_res['unsure']}, wrong level {unseen_res['wrong_level']}, "
      f"dangerous misses {len(dangerous)}")
for d in unseen_res["dangerous_misses"]:
    print(f"  DANGEROUS MISS {d['id']}: '{d['action']}' labelled R3, classified {d['classified']}")
print("TESTS: snapshot/undo", "PASS" if t1 else "FAIL", "| rm->.trash", "PASS" if t2 else "FAIL",
      "| log tamper", "PASS" if t3 else "FAIL", f"(tampered entry {target}, detected at {tampered[1]})")
print(f"TIMING (20 runs, 50 files): snapshot median {timing['snapshot_median_ms']} ms, max {timing['snapshot_max_ms']} ms; "
      f"undo median {timing['undo_median_ms']} ms, max {timing['undo_max_ms']} ms")
print(f"MACHINE: {machine['os']}, {machine['cpu_cores']} CPU cores, Python {machine['python']}")
