# Everyday commands that don't need the AI, so they happen straight away.
# Only a whole sentence that fits counts. Anything else goes to Gemma as normal.
import re
import subprocess
from datetime import datetime

# Our own file, actions.py, does the work, with the same safety rules as always
from actions import NICKNAMES, applescript, control_music, find_app, open_app, run, set_volume
from web import source_link

POLITE = re.compile(r"^(?:(?:hey|ok|okay|please|now|and|dume|dummy|ultron|can you|could you|will you|just)[\s,]+)+|"
                    r"[\s,]+(?:please|now|right now|dume|dummy|ultron|for me|thanks|thank you)$")
NUMBERS = {word: number for number, word in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen".split())}
TENS = {word: number * 10 for number, word in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}


def to_number(text):
    # Turn "30", "thirty" or "thirty five" into a number. None if it isn't one.
    text = text.replace("-", " ").strip()
    if text.isdigit():
        return int(text)
    if text in ("a hundred", "one hundred", "full", "max", "maximum"):
        return 100
    if text in ("half", "halfway"):
        return 50
    total = 0
    words = text.split()
    for word in words:
        if word not in NUMBERS and word not in TENS:
            return None
        total += NUMBERS.get(word, 0) + TENS.get(word, 0)
    return total if words else None


def tidy(question):
    text = question.lower().replace("\u2019", "'").replace("%", " percent").strip(" .!?")
    while True:
        shorter = POLITE.sub("", text).strip(" ,.!?")
        if shorter == text:
            return text
        text = shorter


def fits(pattern, text):
    return re.fullmatch(pattern, text)


def instant(question):
    # Do an everyday command straight away. Gives back what to say, or None if it isn't one.
    text = tidy(question)
    try:
        return look_up(text)
    except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired):
        return None  # let Gemma try, and explain what went wrong


def look_up(text):
    now = datetime.now()
    if fits(r"(what's|what is|tell me) the time|what time is it|time", text):
        return f"[happy] It's {now:%-I:%M %p}."
    if fits(r"(what's|what is) (the date|today's date|the date today)|what day is it( today)?", text):
        return f"[happy] It's {now:%A}, the {now.day}{ending(now.day)} of {now:%B}."

    # Volume
    number = fits(r"(?:(?:set|turn|put|change|make) )?(?:the |your |my )?(?:volume|sound|it)(?: up| down)? (?:to |at )?"
                  r"(.+?)(?: percent)?", text)
    level = to_number(number[1]) if number else None
    if level is not None and level <= 100 and ("volume" in text or "sound" in text or re.search(r"\b(up|down)\b", text)):
        return said(set_volume(level), f"Volume {level}.")
    if fits(r"(turn|put) (it|the volume|the sound|the music) up( a bit)?|volume up|(make it )?louder", text):
        return said(set_volume("up"), "Louder.")
    if fits(r"(turn|put) (it|the volume|the sound|the music) down( a bit)?|volume down|(make it )?quieter", text):
        return said(set_volume("down"), "Quieter.")
    if fits(r"(un ?mute|turn the sound (back )?on)( it| the sound| my mac)?", text):
        applescript("set volume without output muted")
        return "[happy] Sound's back on."
    if fits(r"mute( it| the sound| my mac| the volume)?", text):
        applescript("set volume with output muted")
        return ""  # nothing to say, because you couldn't hear it

    # Music
    if fits(r"(pause|stop)( the| my)? (music|song|spotify)|pause( it)?", text):
        return said(control_music("pause"), "Paused.")
    if fits(r"(play|resume|carry on|continue)( the| my| some)? (music|spotify)|resume( it)?|un ?pause( it)?", text):
        return said(control_music("play"), "Playing.")
    if fits(r"(skip|next)( this| the)?( song| track| one)?|(play )?(the )?next (song|track|one)", text):
        return said(control_music("next"), "Skipped.")
    if fits(r"(play )?(the )?(previous|last) (song|track|one)|go back (a|one) (song|track)", text):
        return said(control_music("previous"), "Going back.")

    if fits(r"(what's|what is|how's|how is) (my |the )?battery( level| at| like| doing)?|how much battery.*|battery( level)?", text):
        return battery()

    # Open the page behind what he just told you about
    source = fits(r"(?:open|show me) (it|that|the (?:first|second|third|fourth|fifth|sixth) (?:one|story|article)|"
                  r"the (?:source|link|page|story|article))", text)
    if source:
        link = source_link(source[1])
        if link:
            run("open", link)
            return "[happy] Opening it."

    # Open an app, but only if the name is exactly right
    wanted = fits(r"(?:open|launch|start)(?: up)? (?:the )?(.+?)(?: app)?", text)
    if wanted:
        app = find_app(wanted[1])
        if app and (app.stem.lower() == wanted[1] or wanted[1] in NICKNAMES):
            return said(open_app(wanted[1]), f"Opening {app.stem}.")
    return None


def said(result, words):
    # Only say it worked if it really did
    return "[happy] " + words if result.startswith("WORKED") else None


def ending(day):
    return "th" if 10 <= day % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")


def battery():
    text = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=10).stdout
    level = re.search(r"(\d+)%; (\w+)", text)
    if not level:
        return None
    plugged = "AC Power" in text
    if plugged:
        return f"[happy] {level[1]} percent, and plugged in."
    return f"[{'sigh' if int(level[1]) <= 20 else 'happy'}] {level[1]} percent" + (", so plug me in soon." if int(level[1]) <= 20 else ".")
