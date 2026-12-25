# DUME's hands: the only things he is able to do on your Mac.
# The AI can only ask for something on this list. This code decides what happens.
import difflib
import re
import subprocess
from pathlib import Path
from urllib.parse import quote

# Our own file, daily.py, for the weather, reminders and calendar
from daily import add_reminder, get_weather, list_events, list_reminders, set_home_town

HOME = Path.home()

# DUME may only open these kinds of file. Programs and scripts are left out on
# purpose, because opening one of those would run it.
SAFE_FILES = {".pdf", ".doc", ".docx", ".pages", ".txt", ".rtf", ".md", ".odt", ".ppt", ".pptx", ".key",
              ".xls", ".xlsx", ".numbers", ".csv", ".jpg", ".jpeg", ".png", ".heic", ".gif",
              ".mp3", ".m4a", ".wav", ".mp4", ".mov", ".epub"}

WEBSITES = {"youtube": "youtube.com", "google": "google.com", "gmail": "mail.google.com",
            "github": "github.com", "wikipedia": "wikipedia.org", "netflix": "netflix.com",
            "google classroom": "classroom.google.com", "google docs": "docs.google.com",
            "google drive": "drive.google.com", "reddit": "reddit.com", "amazon": "amazon.co.uk"}


def run(*command):
    # Run a Mac command. Each part is passed separately, so words from the AI
    # can never turn into a new command.
    done = subprocess.run(command, capture_output=True, text=True, timeout=30)
    if done.returncode:
        raise RuntimeError(done.stderr.strip()[:200] or "it didn't work")
    return done.stdout.strip()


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
    # Look for a document with these words in its name
    words = [w for w in re.findall(r"[a-z0-9]+", name.lower()) if w not in ("my", "the", "file", "a", "document")]
    if not words:
        return "FAILED: no file name was given."
    search = " && ".join(f"kMDItemDisplayName == '*{word}*'cd" for word in words)
    found = []
    for folder in ("Documents", "Desktop", "Downloads"):
        for line in run("mdfind", "-onlyin", str(HOME / folder), search).splitlines():
            file = Path(line)
            if file.suffix.lower() in SAFE_FILES and file.is_file() and "DUME-" not in line:
                found.append(file)
    if not found:
        return f"FAILED: no document called {name} was found in Documents, Desktop or Downloads."
    newest = max(found, key=lambda file: file.stat().st_mtime)
    run("open", str(newest))
    extra = f" There were {len(found)} matches, so this is the newest." if len(found) > 1 else ""
    return f"WORKED: opened the file {newest.name}.{extra}"


def open_website(site):
    site = site.lower().strip().removeprefix("https://").removeprefix("http://").removeprefix("www.")
    site = WEBSITES.get(site.removesuffix(".com"), site)
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+(/[\w./-]*)?", site):
        return f"FAILED: {site} is not a website address."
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
    "open_file": (open_file, "Find and open one of the owner's documents", {"name": "Words from the file's name"}, "go"),
    "open_website": (open_website, "Open a website", {"site": "Address, such as youtube.com"}, "go"),
    "search_web": (search_web, "Open a web search, only when the owner asks to search the web or Google",
                   {"query": "What to search for"}, "go"),
    "set_volume": (set_volume, "Change the Mac's volume", {"level": "up, down, or a number from 0 to 100"}, "go"),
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
    action, _, needs, safety = ACTIONS[name]
    details = {key: str(details.get(key, "")).strip()[:200] for key in needs}
    if not all(details.values()):
        return "FAILED: something was missing from the request."
    if safety == "ask":
        what = name.split("_")[0] + " " + " ".join(details.values())
        if not ask_owner(f"You want me to {what}. Shall I?"):
            return f"NOT DONE: you asked first, and your owner said no. So you did not {what}."
    # Reminders also look at your own words, to check you really gave a time
    if name == "add_reminder":
        details["question"] = question
    try:
        return action(**details)
    except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired) as problem:
        if "-1743" in str(problem) or "Not authorized" in str(problem):
            return ("FAILED: the Mac blocked it. The owner must allow it in System Settings, "
                    "Privacy and Security, Automation.")
        return f"FAILED: {problem}"
