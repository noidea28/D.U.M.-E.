# Starts DUME's orb and tells it what mood to show
import contextlib
import json
import subprocess
import sys
from pathlib import Path

WINDOW = Path(__file__).parent / "orb_window.py"
window = None
piloting = False


def set_piloting(on):
    # The orb stays blue the whole time Pilot has control
    global piloting
    piloting = on
    show_mood("pilot" if on else "idle")


def start_orb():
    # Run the orb as its own program, so it stays smooth while DUME is busy.
    # It closes by itself when DUME closes.
    global window
    window = subprocess.Popen([sys.executable, str(WINDOW)],
                              stdin=subprocess.PIPE, text=True)


def show_mood(mood, loudness=()):
    # Moods: idle, listening, thinking, speaking, pilot or error.
    # loudness is a list from 0 to 1, with 30 numbers for each second of speech.
    global window
    if piloting:
        mood = "pilot"
    if window is None:
        return
    try:
        window.stdin.write(json.dumps({"mood": mood, "loudness": list(loudness)}) + "\n")
        window.stdin.flush()
    except OSError:
        # The orb was closed, but DUME can carry on without it
        with contextlib.suppress(OSError):
            window.stdin.close()
        window = None
