# Collects what you say and what you type, and passes it to main.py
import json
import os
import queue
import re
import subprocess
import sys
import threading
from pathlib import Path

import orb
import persona
from orb import set_hint, show_mood, show_words
from voice import stop_talking
from wakewords import MY_WORDS, get_wake_words

# Say any of these to make him stop talking
STOP_WORDS = ["be quiet", "stop talking", "shut up dume", "stop dume", "dume stop", "stop ultron", "ultron stop"]

# After DUME answers, you can keep talking without a wake word.
# Say one of these to end the conversation, or just say nothing for 8 seconds.
END_WORDS = ["thank you", "thanks", "that's all", "never mind", "goodbye", "bye",
             "go to sleep", "be quiet", "stop", "stop talking", "stop listening"]

EARS = Path(__file__).parent / "ears.py"
ears = None
talking_together = False  # True during a conversation
waiting = False           # True while he's free for your next message
listening = False         # True from the wake word until you've finished talking
on_stop = []              # other things to stop when you say "stop Dume"
inbox = queue.Queue()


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
    set_hint(words[0])
    return reply


def start_hearing():
    # Run the ears as their own program, so they keep listening while DUME is busy.
    # They close by themselves when DUME closes.
    global ears
    ears = subprocess.Popen([sys.executable, str(EARS)], text=True,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    tell_ears(json.dumps({"wake_words": get_wake_words(), "stop_words": STOP_WORDS}))
    threading.Thread(target=read_ears, daemon=True).start()

    # Words typed in the full-screen display count as typing too
    orb.on_typed = lambda text: inbox.put(("typed", text))
    orb.on_talk = talk_button

    # The DUME app has nowhere to type, so there it's voice only
    if not os.environ.get("DUME_APP"):
        threading.Thread(target=read_typing, daemon=True).start()


def start_listening_now():
    # Listen for the first question without needing a wake word
    global talking_together
    talking_together = True


def is_resting():
    # Is he doing nothing at all?
    return waiting and not listening and not talking_together and not orb.piloting


def talk_button():
    # The microphone button: start listening, stop listening, or stop him talking
    if listening:
        tell_ears("cancel")
    elif waiting:
        tell_ears("reply")
    else:
        stop_talking()


def tell_ears(message):
    try:
        ears.stdin.write(message + "\n")
        ears.stdin.flush()
    except OSError:
        pass  # the ears have stopped, but typing still works


def read_ears():
    # Deal with each message from ears.py
    global talking_together, listening
    for line in ears.stdout:
        message = json.loads(line)
        event = message["event"]
        if event == "ready":
            say_on_screen("I can hear you now. Try saying: " + get_wake_words()[0])
            set_hint(get_wake_words()[0])
        elif event == "wake":
            listening = True
            if orb.piloting:
                persona.become(message["text"])
            else:
                persona.called(message["text"])  # "Hey Ultron" brings out Ultron
            show_mood("listening")
        elif event == "level":
            if listening:
                show_mood("listening", hearing=message["text"])
        elif event == "heard":
            listening = False
            inbox.put(("spoken", message["text"]))
        elif event == "nothing":
            listening = False
            show_mood("idle")
        elif event == "stop":
            talking_together = False
            stop_talking()
            for stop in on_stop:
                stop()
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
    text = re.sub(r"[ ,]+(dume|dummy|doom|doomy|ultron)$", "", text)
    return text in END_WORDS or text in ("", "you")


def next_message(answering=0, patient=False):
    # Wait until you say or type something. When DUME has asked you a question
    # he only waits that many seconds (answering), and "stop" counts as an answer.
    # patient means he listens for longer before you need the wake word again.
    global talking_together, listening, waiting
    while True:
        print("You: ", end="", flush=True)
        tell_ears("asked" if (answering or patient) and talking_together else "reply" if talking_together else "free")
        waiting = True
        try:
            kind, text = inbox.get(timeout=answering or None)
        except queue.Empty:
            print("(no answer)")
            return ""
        finally:
            waiting = False
        tell_ears("busy")
        listening = False
        show_mood("idle")
        talking_together = kind == "spoken"
        show_words("you", text)
        if kind == "typed":
            return text
        print(text)
        if answering or not is_goodbye(text):
            return text
        talking_together = False
        print(f"{persona.name()}: Okay. Say {get_wake_words()[0]} when you need me.")
