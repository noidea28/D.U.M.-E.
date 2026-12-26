# DUME's hands: the only things he is able to do on your Mac.
# The AI can only ask for something on this list. This code decides what happens.
import difflib
import re
import subprocess
from pathlib import Path
from urllib.parse import quote

# Our own file, daily.py, for the weather, reminders and calendar
from daily import add_reminder, get_weather, list_events, list_reminders, set_home_town

# Our own files: emails.py reads email, files.py finds documents, and study.py
# reads them and quizzes you
from emails import NO_SECRETS, PRIVATE, REPLYING, current, draft_reply, list_emails, read_email, write_draft
from files import SAFE_FILES, find_file, run
from study import make_notes, quiz_me, read_copied, read_file
from web import get_news, look_up, read_page

HOME = Path.home()

WEBSITES = {"youtube": "youtube.com", "google": "google.com", "gmail": "mail.google.com",
            "github": "github.com", "wikipedia": "wikipedia.org", "netflix": "netflix.com",
            "google classroom": "classroom.google.com", "google docs": "docs.google.com",
            "google drive": "drive.google.com", "reddit": "reddit.com", "amazon": "amazon.co.uk"}


def applescript(script, *words):
    # AppleScript is how one Mac app controls another
    return run("osascript", "-e", "on run argv\n" + script + "\nend run", *words)


# ---- Apps ----

# Other names for apps. "Music" means Spotify, unless you say "Apple Music".
NICKNAMES = {"vs code": "visual studio code", "vscode": "visual studio code", "browser": "safari",
             "music": "spotify", "my music": "spotify", "apple music": "music"}

def find_app(name):
    # Find the installed app with the closest name
    folders = [Path("/Applications"), Path("/System/Applications"),
               Path("/System/Applications/Utilities"), HOME / "Applications"]
    apps = {app.stem.lower(): app for folder in folders if folder.exists() for app in folder.glob("*.app")}
    apps["finder"] = Path("/System/Library/CoreServices/Finder.app")
    safari = Path("/System/Cryptexes/App/System/Applications/Safari.app")
    if safari.exists():
        apps.setdefault("safari", safari)
    name = re.sub(r"\b(the|app|application)\b", "", name.lower()).strip()
    name = NICKNAMES.get(name, name)
    if name in apps:
        return apps[name]
    inside = sorted((a for a in apps if name and re.search(r"\b" + re.escape(name) + r"\b", a)), key=len)
    close = inside or difflib.get_close_matches(name, apps, 1, 0.75)
    return apps[close[0]] if close else None


def open_app(name):
    app = find_app(name)
    if not app:
        return f"FAILED: there is no app called {name} on this Mac."
    run("open", "-a", str(app))
    return f"WORKED: opened {app.stem}."


def close_app(name):
    app = find_app(name)
    if not app:
        return f"FAILED: there is no app called {name} on this Mac."
    # This asks the app to close politely, so it can still offer to save your work
    applescript("tell application (item 1 of argv) to quit", app.stem)
    return f"WORKED: asked {app.stem} to close."


# ---- Files and websites ----

def open_file(name):
    file, matches = find_file(name, SAFE_FILES)
    if not file:
        return f"FAILED: no document called {name} was found in Documents, Desktop or Downloads."
    run("open", str(file))
    extra = f" There were {matches} matches, so this is the newest." if matches > 1 else ""
    return f"WORKED: opened the file {file.name}.{extra}"


def open_website(site, question=""):
    site = site.lower().strip().removeprefix("https://").removeprefix("http://").removeprefix("www.")
    site = WEBSITES.get(site.removesuffix(".com"), site)
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+(/[\w./-]*)?", site):
        return f"FAILED: {site} is not a website address."
    # Use the browser you named, or your usual one
    named = re.search(r"\b(safari|chrome|firefox)\b", question.lower())
    browser = find_app(named[1]) if named else None
    if browser:
        run("open", "-a", str(browser), "https://" + site)
        return f"WORKED: opened {site} in {browser.stem}."
    run("open", "https://" + site)
    return f"WORKED: opened {site}."


def search_web(query):
    run("open", "https://www.google.com/search?q=" + quote(query))
    return f"WORKED: opened a web search for {query}. You can't see the results yourself."


# ---- Sound and music ----

def set_volume(level):
    now = int(applescript("return output volume of (get volume settings)"))
    level = str(level).lower().strip(" %")
    if level in ("up", "down"):
        new = now + (15 if level == "up" else -15)
    elif re.fullmatch(r"\d{1,3}", level):
        new = int(level)
    else:
        return "FAILED: the volume must be up, down or a number from 0 to 100."
    new = max(0, min(100, new))
    applescript("set volume output volume ((item 1 of argv) as integer)", str(new))
    return f"WORKED: the volume was {now} and is now {new}."


SPOTIFY = {"play": "play", "pause": "pause", "next": "next track", "previous": "previous track"}


def control_music(action):
    if not find_app("spotify"):
        return "FAILED: Spotify isn't installed."
    if action in SPOTIFY:
        applescript(f'tell application "Spotify" to {SPOTIFY[action]}')
        return f"WORKED: told Spotify to {SPOTIFY[action]}."
    if action == "what is playing":
        song = applescript('if application "Spotify" is not running then return "nothing"\n'
                           'tell application "Spotify"\nif player state is not playing then return "nothing"\n'
                           'return (name of current track) & " by " & (artist of current track)\nend tell')
        return f"WORKED: Spotify is playing {song}."
    return "FAILED: DUME can only play, pause, skip, go back or say what is playing."


def find_music(query):
    # Spotify doesn't let other programs start a song by its name
    run("open", "spotify:search:" + quote(query))
    return (f"WORKED: opened Spotify's search for {query}. Nothing is playing yet. "
            "The owner has to press play on the one they want.")


# ---- The safety block ----

# What each action does, what the AI must fill in, and whether to ask you first.
# Anything that isn't on this list can't happen, whatever the AI says.
ACTIONS = {
    "open_app": (open_app, "Open an app on the Mac", {"name": "The app's name"}, "go"),
    "close_app": (close_app, "Close an app on the Mac", {"name": "The app's name"}, "ask"),
    "open_file": (open_file, "Open a document on the screen, only when they say open", {"name": "Words from the file's name"}, "go"),
    "open_website": (open_website, "Open a website, such as YouTube. Use only this, even if they name a browser",
                     {"site": "Address, such as youtube.com"}, "go"),
    "search_web": (search_web, "Open a web search on the screen, only when the owner says Google",
                   {"query": "What to search for"}, "go"),
    "get_news": (get_news, "Get news headlines", {"topic": "top for the main news, or a subject such as football"}, "go"),
    "look_up": (look_up, "Look up a fact on Wikipedia and in the news. Don't use it for things taught at school that never change, "
                "such as science, sums, capital cities or how something works. Use this for anything recent, sport results, "
                "prices, records, people in the news, or facts that may have changed",
                {"query": "Two to six search words, such as: Wimbledon 2026 winner"}, "go"),
    "read_page": (read_page, "Read a web page by its address, or one of the news stories just mentioned",
                  {"which": "The address, or which story, such as the second one"}, "go"),
    "set_volume": (set_volume, "Change the Mac's volume. For example: turn it down to 30, or make it louder", {"level": "up, down, or a number from 0 to 100"}, "go"),
    "control_music": (control_music, "Control the music playing in Spotify",
                      {"action": ["play", "pause", "next", "previous", "what is playing"]}, "go"),
    "find_music": (find_music, "Find a certain song, artist or kind of music in Spotify",
                   {"query": "Song, artist or kind of music"}, "go"),
    "get_weather": (get_weather, "Check the weather forecast",
                    {"place": "The town they named, or home if they didn't name one",
                     "day": "today, tomorrow, or a day such as friday"}, "go"),
    "set_home_town": (set_home_town, "Save the town the owner lives in, only when they say where they live",
                      {"town": "The town's name"}, "go"),
    "add_reminder": (add_reminder, "Add a reminder with a day and time. Only for reminders: "
                     "never use this when they want something put on their calendar",
                     {"text": "What to be reminded about, such as: do my homework",
                      "when": "The day and time as YYYY-MM-DD HH:MM in 24-hour time. "
                              "Write unclear if they gave no time"}, "go"),
    "list_events": (list_events, "Read out what is on the owner's calendar, such as lessons, plans and appointments",
                    {"day": "today, tomorrow, or a day such as friday"}, "go"),
    "list_emails": (list_emails, "Check the owner's inbox and say who has emailed", {"which": ["new", "all"]}, "go"),
    "read_email": (read_email, "Read one email, to say what it says or answer a question about it. "
                   "Not for replying",
                   {"which": "Who sent it or what it's about, or it if they mean the email you just read"}, "go"),
    "draft_reply": (draft_reply, "Write a draft reply to an email. Use this when they say reply, or tell him, her "
                    "or them something, or say yes or no to an email. This never sends it",
                    {"which": "Who sent it or what it's about, or it if they mean the email you just read",
                     "say": "What the owner wants to say"}, "go"),
    "write_draft": (write_draft, "Write a draft of a new email. This never sends it",
                    {"about": "The subject, in a few words", "say": "What the owner wants to say"}, "go"),
    "read_file": (read_file, "Read one of the owner's own documents or code files yourself, to summarise it, "
                  "explain it, find mistakes in it or answer a question about it. For example, my marks code",
                  {"name": "Words from the file's name, or it if they mean the file you just read"}, "go"),
    "read_copied": (read_copied, "Read what the owner just copied. Only when they say copied or clipboard, "
                    "or ask about an error without naming any file", {}, "go"),
    "quiz_me": (quiz_me, "Quiz the owner about a document",
                {"name": "Words from the file's name, or it if they mean the file you just read"}, "go"),
    "make_notes": (make_notes, "Write revision notes about a document and save them",
                   {"name": "Words from the file's name, or it if they mean the file you just read"}, "go"),
    "list_reminders": (list_reminders, "Read out the owner's reminders",
                       {"day": "today, tomorrow, or a day such as friday"}, "go"),
}


def make_tools():
    # Describe the actions in the way Gemma expects
    tools = []
    for name, (_, about, needs, _) in ACTIONS.items():
        fields = {key: {"type": "string", "enum": value} if isinstance(value, list)
                  else {"type": "string", "description": value} for key, value in needs.items()}
        tools.append({"type": "function", "function": {
            "name": name, "description": about,
            "parameters": {"type": "object", "properties": fields, "required": list(needs)}}})
    return tools


TOOLS = make_tools()


def do_action(name, details, ask_owner, question=""):
    # Check an action, ask you first if it's risky, then do it
    if name not in ACTIONS:
        return f"FAILED: {name} is not something DUME can do."
    # "Tell him yes" means answer the email he just read, not read it again
    if name in ("read_email", "list_emails") and current and REPLYING.search(question):
        name, details = "draft_reply", {"which": "it", "say": question}
    action, _, needs, safety = ACTIONS[name]
    details = {key: str(details.get(key, "")).strip()[:200] for key in needs}
    if not all(details.values()):
        return "FAILED: something was missing from the request."
    if safety == "ask":
        what = name.split("_")[0] + " " + " ".join(details.values())
        if not ask_owner(f"You want me to {what}. Shall I?"):
            return f"NOT DONE: you asked first, and your owner said no. So you did not {what}."
    # Look at your own words too: did you give a time, or mention something secret?
    if name in ("add_reminder", "list_emails", "open_website"):
        details["question"] = question
    if name in ("draft_reply", "write_draft") and PRIVATE.search(question):
        return NO_SECRETS
    try:
        return action(**details)
    except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired) as problem:
        if "-1743" in str(problem) or "Not authorized" in str(problem):
            return ("FAILED: the Mac blocked it. The owner must allow it in System Settings, "
                    "Privacy and Security, Automation.")
        return f"FAILED: {problem}"
