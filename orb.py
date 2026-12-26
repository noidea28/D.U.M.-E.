# Starts DUME's orb and full-screen display, and tells them what to show
import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

# Our own file, persona.py, knows whether he's DUME or Ultron
import persona

HERE = Path(__file__).parent
SETTINGS = Path.home() / "Documents" / "DUME-memory" / "settings.json"

windows = {}             # "orb" and "hud", while they're running
piloting = False
now = {"mood": "idle"}   # what they're showing, for a window that opens later
recent = []              # the last few things you both said, for the full-screen display
on_typed = None          # what to do with words typed in the full-screen display
on_talk = None           # what to do when you press its microphone button
started = time.time()    # when he woke up
asked = None             # when you last asked him something
speed = None             # how many seconds he took to answer


def start_window(name, file, **more):
    # Run it as its own program, so it stays smooth while DUME is busy.
    # It closes by itself when DUME closes.
    windows[name] = subprocess.Popen([sys.executable, str(HERE / file)], text=True, stdin=subprocess.PIPE, **more)


def start_orb():
    start_window("orb", "orb_window.py")
    tell(look=get_look())


def tell(**message):
    # Send a message to every window that's open
    message = {**message, "blue": piloting, "who": persona.now}
    now.update({key: value for key, value in message.items() if key in ("look", "hint")})
    for name, window in list(windows.items()):
        send(name, message)


def send(name, message):
    try:
        windows[name].stdin.write(json.dumps(message) + "\n")
        windows[name].stdin.flush()
    except (OSError, ValueError, KeyError):
        windows.pop(name, None)  # it was closed, but DUME can carry on without it


def show_mood(mood, loudness=(), **more):
    # Moods: idle, listening, thinking, speaking, pilot or error.
    # loudness is a list from 0 to 1, with 30 numbers for each second of speech.
    # hearing is how loud you are, from 0 to 1, while he listens.
    global asked, speed
    if mood == "speaking" and asked:
        speed, asked = round(time.time() - asked, 1), None
        more["speed"] = speed
    now["mood"] = mood
    tell(mood=mood, loudness=list(loudness), **more)


def set_piloting(on):
    # The orb stays blue the whole time Pilot mode is on, whatever he's doing
    global piloting
    piloting = on
    show_mood("idle")


def set_hint(wake_word):
    # The words shown under the orb while he's resting
    show_mood("idle", hint=f"Say \u201c{wake_word}\u201d" if wake_word else "")


def show_words(who, text):
    # Show what somebody said ("you", "dume" or "ultron") on the full-screen display
    global asked
    text = re.sub(r"\[[a-z ]+\]\s*", "", text).strip()
    if text:
        if who == "you":
            asked = time.time()
        recent.append((who, text))
        del recent[:-12]
        tell(said=(who, text))


# Change colour as soon as he swaps personality
persona.on_change.append(tell)


# ---- His look: the orb or the face ----

def get_settings():
    try:
        return json.loads(SETTINGS.read_text())
    except (OSError, ValueError):
        return {}


def get_look():
    return get_settings().get("look", "orb")


def set_look(look):
    # Change how he looks, and remember it for next time
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps({**get_settings(), "look": look}, indent=2))
    tell(look=look)


# ---- The full-screen display ----

def hud_is_open():
    return "hud" in windows and windows["hud"].poll() is None


def open_hud():
    if hud_is_open():
        return
    start_window("hud", "hud_window.py", stdout=subprocess.PIPE)
    threading.Thread(target=read_hud, args=(windows["hud"],), daemon=True).start()
    send("hud", {"mood": now["mood"], "look": now.get("look", "orb"), "hint": now.get("hint", ""), "blue": piloting,
                 "who": persona.now, "since": started, "speed": speed})
    for who, text in recent:
        send("hud", {"said": (who, text)})
    send("orb", {"hidden": True})


def close_hud():
    # Also used to get out of the way, when something else needs the screen
    window = windows.pop("hud", None)
    if window:
        try:
            window.stdin.close()
        except OSError:
            pass
    send("orb", {"hidden": False})


def read_hud(window):
    # Words typed in the display, or you closing it with Esc
    for line in window.stdout:
        message = json.loads(line)
        if message.get("closed"):
            break
        if message.get("typed") and on_typed:
            on_typed(message["typed"])
        if message.get("talk") and on_talk:
            on_talk()
    if windows.get("hud") is window:
        close_hud()


# ---- Asking for them out loud ----

FILLER = r"(?:(?:hey|ok|okay|please|dume|dummy|ultron|now|can you|could you|will you|let me|i want(?: to see)?|let's)[\s,]+)*"
HUD = r"(?:h ?u ?d|hood|hut|heads up display|full ?screen(?: mode| display| view)?|big screen|display)"
COMMANDS = [
    ("open", rf"{FILLER}(?:open|show|start|go(?: to| into)?|see|turn on|launch|make it|switch to|bring up)?\s*(?:me )?(?:the |your |in )?{HUD}(?: on| up)?"),
    ("close", rf"{FILLER}(?:close|hide|exit|leave|turn off|shut|get out of|stop) (?:the |your )?{HUD}|{FILLER}(?:go |be |get )?(?:small|smaller)(?: again)?"),
    ("face", rf"{FILLER}(?:show|give|let me see|see|put on|use|wear)?\s*(?:me )?(?:your|the|a) face(?: on| please| mode)?"
             rf"|{FILLER}(?:go (?:to|into) |switch to |turn on )?(?:face|human|humanoid) mode"
             rf"|{FILLER}(?:change|turn|switch|go) (?:in)?to (?:your|a|the) face|{FILLER}(?:put|turn) (?:your|the) face on"),
    ("orb", rf"{FILLER}(?:go |change |turn |switch )?(?:back )?(?:in)?to (?:the |an |your )?orb(?: mode| again)?"
            rf"|{FILLER}(?:show (?:me )?(?:the |your )?orb|orb mode|hide your face|take your face off|no face)"),
]


def display_command(question):
    # Do something like "show me your face". Gives back what to say, or None.
    text = re.sub(r"(?:[\s,]+(?:please|now|again))+$", "", question.lower().replace("\u2019", "'").strip(" .!?"))
    for command, pattern in COMMANDS:
        if re.fullmatch(pattern, text):
            if command == "open":
                open_hud()
                return "[happy] Going big."
            if command == "close":
                close_hud()
                return "[happy] Back to small."
            set_look(command)
            return "[chuckle] Handsome, aren't I?" if command == "face" else "[happy] Back to the orb."
    return None
