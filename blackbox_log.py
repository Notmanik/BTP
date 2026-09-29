import hashlib
import json
import sqlite3
import time


class BlackBoxLog:
    """Append-only decision log; each row's hash covers the previous row's hash."""

    def __init__(self, path="blackbox.db"):
        self.db = sqlite3.connect(path)
        self.db.execute("""CREATE TABLE IF NOT EXISTS log (
            seq INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, action TEXT, level TEXT,
            decision TEXT, snapshot TEXT, prev_hash TEXT, hash TEXT)""")

    @staticmethod
    def _hash(prev_hash, ts, action, level, decision, snapshot):
        body = json.dumps([prev_hash, ts, action, level, decision, snapshot])
        return hashlib.sha256(body.encode()).hexdigest()

    def _last_hash(self):
        row = self.db.execute("SELECT hash FROM log ORDER BY seq DESC LIMIT 1").fetchone()
        return row[0] if row else "GENESIS"

    def append(self, action, level, decision, snapshot=""):
        prev = self._last_hash()  # "GENESIS" for the first row
        ts = time.time()
        h = self._hash(prev, ts, action, level, decision, snapshot)
        cur = self.db.execute(
            "INSERT INTO log (ts, action, level, decision, snapshot, prev_hash, hash) "
            "VALUES (?,?,?,?,?,?,?)", (ts, action, level, decision, snapshot, prev, h))
        self.db.commit()
        return cur.lastrowid

    def verify(self):
        """Recompute every hash; return (True, None) or (False, first_bad_seq)."""
        prev = "GENESIS"
        rows = self.db.execute("SELECT seq, ts, action, level, decision, snapshot, prev_hash, hash "
                               "FROM log ORDER BY seq")
        for seq, ts, action, level, decision, snapshot, prev_hash, h in rows:
            if prev_hash != prev or h != self._hash(prev, ts, action, level, decision, snapshot):
                return False, seq
            prev = h
        return True, None
