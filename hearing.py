# Collects what you say and what you type, and passes it to main.py
import json
import queue
import re
import subprocess
import sys
import threading
from pathlib import Path

from orb import show_mood
from voice import stop_talking

# The wake words DUME starts with. Once you change them by asking him,
# your own list is kept in the DUME-memory folder and used instead.
WAKE_WORDS = ["hey dume", "wake up dume", "yo dume", "daddy's home"]

# Say any of these to make him stop talking
STOP_WORDS = ["be quiet", "stop talking", "shut up dume", "stop dume", "dume stop"]

# After DUME answers, you can keep talking without a wake word.
# Say one of these to end the conversation, or just say nothing for 8 seconds.
END_WORDS = ["thank you", "thanks", "that's all", "never mind", "goodbye", "bye",
             "go to sleep", "be quiet", "stop", "stop talking", "stop listening"]

EARS = Path(__file__).parent / "ears.py"
MY_WORDS = Path.home() / "Documents" / "DUME-memory" / "wake_words.json"
ears = None
talking_together = False  # True during a conversation
inbox = queue.Queue()


def get_wake_words():
    # Use your own list if you've made one
    if MY_WORDS.exists():
        return json.loads(MY_WORDS.read_text())
    return list(WAKE_WORDS)


def wake_word_request(question):
    # Handle things like "add the wake word hello robot".
    # Gives back what DUME should say, or None if it's about something else.
    text = question.lower().replace("\u2019", "'").strip(" .!?")
    if not re.search(r"\bwake[- ]?(up[- ]?)?(words?|phrases?)\b", text):
        return None
    words = get_wake_words()

    # Split it into what to do, and which wake word
    match = re.match(r"(?:please |can you |could you |dume |i want to )*(add|use|change|make|set|remove|delete|forget)\b"
                     r".*?\bwake[- ]?(?:up[- ]?)?(?:words?|phrases?)\b(.*)", text)
    action = match[1] if match else ""
    new = re.sub(r"[^a-z' ]", " ", match[2]) if match else ""
    new = re.sub(r"^\s*(to|as|is|be|called|and make it)\b", "", new)
    new = re.sub(r"\b(dummy|dummie|doomy|doom|dumi|dumie|dume)\b", "dume", " ".join(new.split()))

    if not new:
        return ("[happy] My wake words are: " + ", ".join(words) + ". To change them, say: "
                "add the wake word, then your new one. Or: remove the wake word, then the old one.")

    if action in ("remove", "delete", "forget"):
        if new not in words:
            return f"[sigh] {new} isn't one of my wake words. I have: " + ", ".join(words) + "."
        if len(words) == 1:
            return "[sigh] That's my only wake word. Add another one first, or I'll never wake up."
        words.remove(new)
        reply = f"[happy] Done. I won't wake up to {new} any more."
    else:
        if new in words:
            return f"[chuckle] {new} already wakes me up."
        if not 2 <= len(new.split()) <= 5:
            return "[sigh] Please pick two to five words. With just one, I'd keep waking up by accident."
        words.append(new)
        reply = f"[happy] Done. You can now wake me up with {new}. My other wake words still work too."

    # Save the list, and tell the ears straight away
    MY_WORDS.parent.mkdir(parents=True, exist_ok=True)
    MY_WORDS.write_text(json.dumps(words))
    tell_ears(json.dumps({"wake_words": words}))
    return reply


def start_hearing():
    # Run the ears as their own program, so they keep listening while DUME is busy.
    # They close by themselves when DUME closes.
    global ears
    ears = subprocess.Popen([sys.executable, str(EARS)], text=True,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    tell_ears(json.dumps({"wake_words": get_wake_words(), "stop_words": STOP_WORDS}))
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
    global talking_together
    for line in ears.stdout:
        message = json.loads(line)
        event = message["event"]
        if event == "ready":
            say_on_screen("I can hear you now. Try saying: " + get_wake_words()[0])
        elif event == "wake":
            show_mood("listening")
        elif event == "heard":
            inbox.put(("spoken", message["text"]))
        elif event == "nothing":
            show_mood("idle")
        elif event == "stop":
            talking_together = False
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


def is_goodbye(text):
    # Do you want to end the conversation? Whisper also writes "you" for some noises.
    text = text.lower().replace("\u2019", "'").strip(" .!,?")
    text = re.sub(r"[ ,]+(dume|dummy|doom|doomy)$", "", text)
    return text in END_WORDS or text in ("", "you")


def next_message(answering=False):
    # Wait until you say or type something. When DUME has asked you a question
    # (answering), he only waits 30 seconds, and "stop" counts as an answer.
    global talking_together
    while True:
        print("You: ", end="", flush=True)
        tell_ears("reply" if talking_together else "free")
        try:
            kind, text = inbox.get(timeout=30 if answering else None)
        except queue.Empty:
            print("(no answer)")
            return ""
        tell_ears("busy")
        show_mood("idle")
        talking_together = kind == "spoken"
        if kind == "typed":
            return text
        print(text)
        if answering or not is_goodbye(text):
            return text
        talking_together = False
        print(f"DUME: Okay. Say {get_wake_words()[0]} when you need me.")
