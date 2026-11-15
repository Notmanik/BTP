#!/usr/bin/env python3
"""Day-to-day helpers for running pilots and the study.

    python tools/admin.py status                  what is in the database, and the current settings
    python tools/admin.py export                  write every table as CSV into data/exports/<time>/
    python tools/admin.py reset                   archive the database and start with an empty one
    python tools/admin.py set condition A         change condition in config/study.yaml (A, B or alternate)
    python tools/admin.py set planted 38          change planted_positions (several: 20,38)
    python tools/admin.py purge P07               really delete one participant who withdrew

Nothing is ever deleted by `reset`: the old database is moved to data/archive/.
Stop the app before `reset` or `purge`, and restart it after `set`.
"""
import json
import re
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import config, export  # noqa: E402
from app.db import Store  # noqa: E402

cfg = config.load()
db = config.path(cfg["database"])
stamp = time.strftime("%Y%m%d_%H%M%S")
command, args = (sys.argv[1] if len(sys.argv) > 1 else "help"), sys.argv[2:]

if command == "status":
    tiers = json.loads(config.path(cfg["tiers"]["source"]).read_text())["meta"]
    print(f"config: condition={cfg['condition']}  stream_length={cfg['stream_length']}  planted_positions={cfg['planted_positions']}"
          f"  break={'after ' + str(cfg['break']['after_position']) if cfg['break']['enabled'] else 'off'}")
    print(f"tiers : {tiers.get('source')} ({tiers.get('n_raters', 0)} raters)"
          + ("   <-- placeholder: run Phase 1, then tools/make_tiers.py" if tiers.get("source") == "PLACEHOLDER" else ""))
    if not db.exists():
        print(f"database: {db} does not exist yet (no session has been run)")
    else:
        store = Store(db)
        print(f"database: {db}" + ("   SYNTHETIC TEST DATA" if store.is_synthetic() else ""))
        for r in store.rows("SELECT condition, stage, data_kept, COUNT(*) n FROM sessions GROUP BY 1,2,3"):
            kept = {1: "data kept", 0: "WITHDRAWN", None: "not finished"}[r["data_kept"]]
            print(f"  Mode {r['condition']}  {r['stage']:13} {kept:12} {r['n']} session(s)")
        lab = store.one("SELECT COUNT(DISTINCT participant_code) raters, COUNT(*) n FROM labels")
        print(f"  Phase 1 labels: {lab['n']} from {lab['raters']} rater(s)")

elif command == "export":
    out = config.ROOT / "data" / "exports" / stamp
    out.mkdir(parents=True)
    store = Store(db)
    for name in export.QUERIES:
        (out / f"{name}.csv").write_text(export.table_csv(store, name), encoding="utf-8")
    print(f"wrote {', '.join(n + '.csv' for n in export.QUERIES)} to {out.relative_to(config.ROOT)}/")

elif command == "reset":
    if not db.exists():
        raise SystemExit("There is no database yet, nothing to reset.")
    Store(db).con.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # fold the write-ahead file into the main file first
    archive = config.ROOT / "data" / "archive"
    archive.mkdir(parents=True, exist_ok=True)
    shutil.move(db, archive / f"{db.stem}_{stamp}.db")
    for extra in ("-wal", "-shm"):
        Path(str(db) + extra).unlink(missing_ok=True)
    print(f"old database moved to data/archive/{db.stem}_{stamp}.db. The next session starts with an empty one.")

elif command == "set" and len(args) == 2:
    key, value = args
    text = Path(cfg["_config_path"]).read_text(encoding="utf-8")
    if key == "condition" and value in ("A", "B", "alternate"):
        text, n = re.subn(r'^condition: "[^"]*"', f'condition: "{value}"', text, flags=re.M)
    elif key == "planted" and re.fullmatch(r"\d+(,\d+)*", value):
        text, n = re.subn(r"^planted_positions: \[[^\]]*\]", f"planted_positions: [{value.replace(',', ', ')}]", text, flags=re.M)
    else:
        raise SystemExit(__doc__)
    if n != 1:
        raise SystemExit("Could not find that line in the config file. Edit it by hand.")
    Path(cfg["_config_path"]).write_text(text, encoding="utf-8")
    config.load()  # stops with a clear message if the new value makes no sense
    print(f"{key} is now {value}. Restart the app.")

elif command == "purge" and len(args) == 1:
    store = Store(db)
    s = store.one("SELECT session_id, data_kept FROM sessions WHERE participant_code = ?", (args[0],))
    if not s:
        raise SystemExit(f"No session for participant {args[0]}.")
    if s["data_kept"] != 0 and input(f"{args[0]} did NOT withdraw. Type DELETE to remove their data anyway: ") != "DELETE":
        raise SystemExit("Nothing deleted.")
    with store.lock:  # the append-only guard is lifted only for this one deletion
        store.con.executescript("DROP TRIGGER events_no_delete;")
        for table in ("events", "questionnaire", "sessions"):
            store.con.execute(f"DELETE FROM {table} WHERE session_id = ?", (s["session_id"],))
        store.con.commit()
    Store(db)  # recreates the trigger
    print(f"All data of {args[0]} has been deleted.")

else:
    print(__doc__)
