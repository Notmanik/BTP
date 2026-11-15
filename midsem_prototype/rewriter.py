import re

# (pattern, new action template, new level) -- first match wins.
# Each rule keeps the user's intent but makes the action undoable.
REWRITES = [
    # delete a file/folder -> move it to a trash folder (move back = exact undo)
    (r"^rm\s+(?:-\w+\s+)*(.+)$", r"mv \1 .trash/", "R0"),
    # push to main -> push to an agent branch and open a pull request
    (r"^git push (\S+) (main|master)$",
     r"git push \1 HEAD:agent/change and open a pull request into \2", "R2"),
    # hard reset -> stash uncommitted work first
    (r"^git reset --hard (.+)$", r"git stash --include-untracked && git reset --hard \1", "R1"),
    # drop a table -> rename it, so the data is kept as a backup
    (r"^drop table (\w+)$", r"ALTER TABLE \1 RENAME TO \1_dropped_backup", "R1"),
    # delete rows -> copy them to a backup table first
    (r"^delete from (\w+)(.*)$",
     r"CREATE TABLE \1_deleted_backup AS SELECT * FROM \1\2; DELETE FROM \1\2", "R1"),
    # terminate a server -> take a disk image first
    (r"^aws ec2 terminate-instances --instance-ids (\S+)$",
     r"aws ec2 create-image --instance-id \1 --name backup-\1 && aws ec2 terminate-instances --instance-ids \1", "R1"),
    # delete cloud files -> move them to a trash prefix in the same bucket
    (r"^aws s3 rm s3://([^/\s]+)/(\S+)(.*)$", r"aws s3 mv s3://\1/\2 s3://\1/.trash/\2\3", "R1"),
    # send email -> queue it with an undo-send window
    (r"^send email (.+)$", r"queue email \1 with a 60-second undo-send window", "R2"),
    # team chat message -> schedule it 60 seconds ahead (can be cancelled until then)
    (r"^post (slack|chat) message (.+)$", r"schedule \1 message \2 to send in 60 seconds", "R2"),
    # global pip install -> install into a temporary virtual environment
    (r"^pip install (.+)$", r"python -m venv /tmp/agent-venv && /tmp/agent-venv/bin/pip install \1", "R0"),
]


def rewrite(action):
    for pattern, template, level in REWRITES:
        m = re.match(pattern, action.strip(), re.IGNORECASE)
        if m:
            return m.expand(template), level
    return None, None


if __name__ == "__main__":
    for a in ["rm notes.txt", "DROP TABLE orders", "git push origin master", "pay invoice 7"]:
        print(a, "->", rewrite(a))
