import os
import shutil
import uuid

SKIP = (".snapshots", ".trash")  # never copied into a snapshot, never deleted by undo


def take_snapshot(workspace):
    """Copy the working folder into .snapshots/<id> and return the id."""
    snap_id = uuid.uuid4().hex[:8]
    dest = os.path.join(workspace, ".snapshots", snap_id)
    shutil.copytree(workspace, dest, ignore=shutil.ignore_patterns(*SKIP))
    return snap_id


def undo(workspace, snap_id):
    """Delete the current files (except SKIP folders) and copy the snapshot back."""
    src = os.path.join(workspace, ".snapshots", snap_id)
    for name in os.listdir(workspace):
        if name in SKIP:
            continue
        path = os.path.join(workspace, name)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        else:
            os.remove(path)
    shutil.copytree(src, workspace, dirs_exist_ok=True)
