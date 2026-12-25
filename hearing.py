# Collects what you say and what you type, and passes it to main.py
import json
import queue
import subprocess
import sys
import threading
from pathlib import Path

from orb import show_mood
from voice import stop_talking

# Say any of these to wake DUME up. Add or change them however you like!
# Two or three words work best. Restart DUME after changing them.
WAKE_WORDS = ["hey dume", "wake up dume", "yo dume", "daddy's home"]

# Say any of these to make him stop talking
STOP_WORDS = ["be quiet", "stop talking", "shut up dume", "stop dume", "dume stop"]

EARS = Path(__file__).parent / "ears.py"
ears = None
inbox = queue.Queue()


def start_hearing():
    # Run the ears as their own program, so they keep listening while DUME is busy.
    # They close by themselves when DUME closes.
    global ears
    ears = subprocess.Popen([sys.executable, str(EARS)], text=True,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    tell_ears(json.dumps({"wake_words": WAKE_WORDS, "stop_words": STOP_WORDS}))
    threading.Thread(target=read_ears, daemon=True).start()
    threading.Thread(target=read_typing, daemon=True).start()


def tell_ears(message):
    try:
        ears.stdin.write(message + "\n")
        ears.stdin.flush()
    except OSError:
        pass  # the ears have stopped, but typing still works


def read_ears():
    # Deal with each message from ears.py
    for line in ears.stdout:
        message = json.loads(line)
        event = message["event"]
        if event == "ready":
            say_on_screen("I can hear you now. Try saying: " + WAKE_WORDS[0])
        elif event == "wake":
            show_mood("listening")
        elif event == "heard":
            inbox.put(("spoken", message["text"]))
        elif event == "nothing":
            show_mood("idle")
        elif event == "stop":
            stop_talking()
        elif event == "blocked":
            say_on_screen("I can't hear anything. Allow the microphone in System Settings > "
                          "Privacy & Security > Microphone, then restart me.")
    say_on_screen("My ears have stopped working, but you can still type.")


def read_typing():
    # Pass on each line you type. Just pressing Return makes DUME stop talking.
    for line in sys.stdin:
        if line.strip():
            inbox.put(("typed", line.strip()))
        else:
            stop_talking()
    inbox.put(("typed", "quit"))


def say_on_screen(text):
    print(f"\r({text})\nYou: ", end="", flush=True)


def next_message():
    # Wait until you say or type something
    print("You: ", end="", flush=True)
    tell_ears("free")
    kind, text = inbox.get()
    tell_ears("busy")
    show_mood("idle")
    if kind == "spoken":
        print(text)
    return text
