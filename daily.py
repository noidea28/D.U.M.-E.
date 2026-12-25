# Helps with your day: the weather and reminders
import json
import re
import subprocess
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

# Our own file, macprograms.py, which builds the small calendar program
from macprograms import get_program

SETTINGS = Path.home() / "Documents" / "DUME-memory" / "settings.json"
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

# What the weather service's code numbers mean
SKY = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "foggy", 48: "foggy",
       51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 56: "icy drizzle", 57: "icy drizzle",
       61: "light rain", 63: "rain", 65: "heavy rain", 66: "icy rain", 67: "icy rain",
       71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow", 80: "light showers", 81: "showers",
       82: "heavy showers", 85: "snow showers", 86: "heavy snow showers", 95: "thunderstorms",
       96: "thunderstorms with hail", 99: "thunderstorms with hail"}


# ---- Weather (the only part that uses the internet) ----

def ask_internet(address, **details):
    # Only the place is ever sent: nothing about you, and no account
    with urllib.request.urlopen(address + "?" + urllib.parse.urlencode(details), timeout=10) as reply:
        return json.load(reply)


def get_home():
    return json.loads(SETTINGS.read_text()).get("town") if SETTINGS.exists() else None


def find_place(town):
    # Turn the name of a town into a spot on the map
    found = ask_internet("https://geocoding-api.open-meteo.com/v1/search", name=town, count=1)
    return found["results"][0] if found.get("results") else None


def set_home_town(town):
    place = find_place(town)
    if not place:
        return f"FAILED: no town called {town} was found."
    settings = json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {}
    settings["town"] = {key: place.get(key) for key in ("name", "country", "latitude", "longitude")}
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps(settings, indent=2))
    return f"WORKED: saved {place['name']}, {place.get('country', '')} as the owner's town. " + get_weather("home", "today")


def find_day(day):
    # Turn "tomorrow" or "friday" into how many days from now. None if it's not clear.
    day = day.lower().strip()
    if day in ("today", "now", "tonight"):
        return 0
    if day == "tomorrow":
        return 1
    if day in DAYS:
        return (DAYS.index(day) - date.today().weekday()) % 7
    return None


def get_weather(place, day):
    if place.lower().strip() in ("home", "here"):
        spot = get_home()
        if not spot:
            return "FAILED: you don't know the owner's town yet. Ask them which town they live in."
    else:
        spot = find_place(place)
        if not spot:
            return f"FAILED: no place called {place} was found."
    day = day.lower().strip()
    ahead = find_day(day)
    if ahead is None:
        return "FAILED: you can only check today, tomorrow or a day in the next week."

    report = ask_internet(
        "https://api.open-meteo.com/v1/forecast", latitude=spot["latitude"], longitude=spot["longitude"],
        timezone="auto", forecast_days=7, current="temperature_2m,weather_code",
        daily="weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max")
    days = report["daily"]
    text = (f"WORKED: the weather in {spot['name']} {'on ' + day if day in DAYS else day}: "
            f"{SKY.get(days['weather_code'][ahead], 'mixed')}, high {round(days['temperature_2m_max'][ahead])}, "
            f"low {round(days['temperature_2m_min'][ahead])} degrees Celsius, "
            f"{days['precipitation_probability_max'][ahead]} percent chance of rain or snow.")
    if ahead == 0:
        text += (f" Right now it is {round(report['current']['temperature_2m'])} degrees "
                 f"and {SKY.get(report['current']['weather_code'], 'mixed')}.")
    return text


# ---- Reminders (kept in Apple's Reminders app, so they work when DUME is off) ----

def applescript(script, *words):
    done = subprocess.run(["osascript", "-e", "on run argv\n" + script + "\nend run", *words],
                          capture_output=True, text=True, timeout=30)
    if done.returncode:
        raise RuntimeError(done.stderr.strip()[:200] or "it didn't work")
    return done.stdout.strip()


ADD = """
set due to current date
set day of due to 1
set year of due to (item 2 of argv) as integer
set month of due to (item 3 of argv) as integer
set day of due to (item 4 of argv) as integer
set time of due to (item 5 of argv) as integer
tell application "Reminders" to make new reminder with properties {name:(item 1 of argv), due date:due, remind me date:due}
"""

LIST = """
set found to ""
set limit to (current date) + ((item 1 of argv) as integer) * days
set time of limit to 86399
tell application "Reminders"
    repeat with r in (reminders whose completed is false and due date is not missing value and due date is less than limit)
        set d to due date of r
        set found to found & (name of r) & tab & (year of d) & "-" & ((month of d) as integer) & "-" & (day of d) & "-" & (time of d) & linefeed
    end repeat
end tell
return found
"""


# ---- Calendar (DUME can only read it) ----

def list_events(day):
    ahead = find_day(day)
    if ahead is None:
        return "FAILED: you can only check today, tomorrow or a day in the next week."
    start = datetime.combine(date.today() + timedelta(days=ahead), datetime.min.time())
    end = start + timedelta(days=1)
    done = subprocess.run([get_program("events"), str(start.timestamp()), str(end.timestamp())],
                          capture_output=True, text=True, timeout=80)
    if done.returncode == 2:
        return ("FAILED: the Mac won't let you see the calendar. The owner must turn on DUME in "
                "System Settings, Privacy and Security, Calendars.")
    if done.returncode:
        raise RuntimeError(done.stderr.strip()[:200] or "the calendar didn't work")

    found = []
    for event in json.loads(done.stdout):
        begins = datetime.fromtimestamp(event["start"])
        if event["all_day"] or begins < start:
            when = "all day"
        else:
            when = f"{begins:%-I:%M %p} to {datetime.fromtimestamp(event['end']):%-I:%M %p}"
        place = event["place"].splitlines()[0][:60] if event["place"].strip() else ""
        found.append(f"{event['title'][:80]}, {when}" + (f", at {place}" if place else ""))
    if not found:
        return f"WORKED: there is nothing on the calendar for {day}."
    extra = f" and {len(found) - 12} more" if len(found) > 12 else ""
    return f"WORKED: the calendar for {day} has {len(found)}. Mention every one: " + "; ".join(found[:12]) + extra + "."


# ---- The good morning brief ----

WANTS_BRIEF = re.compile(
    r"^(good morning|morning)( dume| dummy| doom| doomy)?$|\b(morning|daily) (brief|briefing|summary)\b"
    r"|^(brief me|what does my day look like|what's my day like|how's my day looking)", re.IGNORECASE)


def wants_brief(question):
    return bool(WANTS_BRIEF.search(re.sub(r"[.,!?]", "", question.replace("\u2019", "'")).strip()))


def daily_brief():
    # Gather everything for today. If one part doesn't work, still give the rest.
    results = []
    for name, look in (("WEATHER", lambda: get_weather("home", "today")),
                       ("CALENDAR", lambda: list_events("today")),
                       ("REMINDERS", lambda: list_reminders("today"))):
        try:
            results.append(f"{name}: {look()}")
        except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError):
            results.append(f"{name}: FAILED: you couldn't check this just now.")
    return results


def say_when(when):
    # Write a time the way people say it
    ahead = (when.date() - date.today()).days
    day = {-1: "yesterday", 0: "today", 1: "tomorrow"}.get(ahead, when.strftime("%A %-d %B"))
    return f"{day} at {when.strftime('%-I:%M %p')}"


# Words that show you gave a time, such as "at 6", "tonight" or "in an hour"
GAVE_TIME = re.compile(
    r"\d|\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty"
    r"|half|quarter|noon|midday|midnight|morning|afternoon|evening|tonight|night|lunchtime|bedtime"
    r"|an hour|a minute|a few minutes|a couple of)\b", re.IGNORECASE)


def add_reminder(text, when, question=""):
    # Check the time ourselves, instead of trusting the AI. It sometimes makes one up.
    if question and not GAVE_TIME.search(question):
        return f"FAILED: the owner didn't say when. Ask them what time they want to be reminded to {text}."
    try:
        when = datetime.strptime(when.replace("T", " ")[:16], "%Y-%m-%d %H:%M")
    except ValueError:
        return "FAILED: it wasn't clear when. Ask the owner what day and time they want."
    if when < datetime.now():
        return f"FAILED: {say_when(when)} has already passed. Ask the owner what time they meant."
    if when > datetime.now() + timedelta(days=730):
        return "FAILED: that's more than two years away. Ask the owner what day they meant."
    applescript(ADD, text, str(when.year), str(when.month), str(when.day), str(when.hour * 3600 + when.minute * 60))
    return f"WORKED: added a reminder to {text}, for {say_when(when)}."


def list_reminders(day):
    ahead = find_day(day)
    if ahead is None:
        return "FAILED: you can only check today, tomorrow or a day in the next week."
    found = []
    for line in applescript(LIST, str(ahead)).splitlines():
        text, _, stamp = line.rpartition("\t")
        year, month, day_number, seconds = (int(part) for part in stamp.split("-"))
        when = datetime(year, month, day_number) + timedelta(seconds=seconds)
        # Show that day's reminders. For today, also show ones you've missed.
        if (when.date() - date.today()).days == ahead or (ahead == 0 and when.date() < date.today()):
            start = "MISSED: " if when < datetime.now() else ""
            found.append((when, f"{start}{text}, {say_when(when)}"))
    if not found:
        return f"WORKED: there are no reminders for {day}."
    return f"WORKED: there are {len(found)}. Mention every one, missed ones too: " + "; ".join(text for _, text in sorted(found)[:10]) + "."
