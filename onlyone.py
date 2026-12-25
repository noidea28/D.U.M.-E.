# Makes sure only one DUME runs at a time. Two would talk over each other
# and overwrite each other's memories.
import fcntl
from pathlib import Path

LOCK = Path.home() / "Documents" / "DUME-memory" / "running.lock"
held = None


def claim():
    # Take the lock and keep it until this program ends. False if DUME already has it.
    global held
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    file = open(LOCK, "w")
    try:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        file.close()
        return False
    held = file
    return True


def is_running():
    # Is DUME awake? Try the lock for a moment, then let go of it.
    with open(LOCK, "a") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
        fcntl.flock(file, fcntl.LOCK_UN)
        return False
