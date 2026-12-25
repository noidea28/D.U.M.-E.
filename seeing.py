# DUME's eyes: takes one photo, only when you ask him to look at something
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

# ffmpeg is the free program that takes the photo
FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"

# The camera only comes on when you say something like these
ASKING_TO_LOOK = re.compile(
    r"\b(holding( this| these| it| something)? up( here| now| there| to you| for you)?$|(am i|i'm|i am|im) (holding|wearing|showing)"
    r"|look at (this|me|what i)|(can|do|did) you see (this|me|what i)|take a look at (this|me|what i)|^take a look$|use (your|the|my) camera|through (your|the|my) camera"
    r"|what do you see|what can you see|in my hand"
    r"|(what|who|which)( is|'s|s| are| kind of \w+ is| colou?r is| type of \w+ is) (this|these)( here| thing| things)?$"
    r"|(read|identify|recogni[sz]e) (this|these)( for me| to me)?$)")

# Ways DUME has misheard "what am I holding?"
MISHEARD = re.compile(
    r"^(and |so |hey |ok |okay )?(what.{0,22}\bholding( up| then| there| in| now| here)*"
    r"|what('s| is)? (my|am i|i'm|im) (hole|whole|hold)( then| there| up| in| now)*)$")

# Told to Gemma together with the photo
LOOK = """
A photo from the Mac's camera is attached. It was taken just now because your owner asked you to look.
Answer their question using what you can really see in the photo.
If they are holding something, talk about that thing and not the background.
If the photo is too dark, blurry or unclear to be sure, say so and ask them to hold it closer.
Never guess who a person is from their face.
"""


def wants_look(question):
    # Is this a question DUME needs to look for?
    question = question.lower().replace("\u2019", "'").strip(" .!?")
    return bool(ASKING_TO_LOOK.search(question) or MISHEARD.search(question))


def find_camera():
    # Choose the normal camera, and never the screen or the desk view
    found = subprocess.run([FFMPEG, "-hide_banner", "-f", "avfoundation", "-list_devices", "true", "-i", ""],
                           capture_output=True, text=True).stderr
    cameras = re.findall(r"\] \[\d+\] (.+)", found.split("audio devices")[0])
    cameras = [c for c in cameras if "Capture screen" not in c and "Desk View" not in c]
    built_in = [c for c in cameras if "MacBook" in c or "FaceTime" in c]
    return (built_in or cameras or [None])[0]


def take_photo():
    # Take one photo and give it back, or None if the camera didn't work
    try:
        camera = find_camera()
        if not camera:
            return None

        # The photo goes in a temporary folder that deletes itself straight away
        with tempfile.TemporaryDirectory() as folder:
            photo = Path(folder) / "photo.jpg"
            # Run the camera for a moment so it can adjust to the light, and keep
            # only the last picture, shrunk so that Gemma can read it quickly
            subprocess.run([FFMPEG, "-loglevel", "error", "-f", "avfoundation", "-framerate", "30",
                            "-i", camera + ":none", "-t", "1.5", "-vf", "scale=1024:-2",
                            "-q:v", "3", "-update", "1", "-y", str(photo)],
                           capture_output=True, timeout=20)
            return photo.read_bytes() if photo.exists() else None
    except (OSError, subprocess.TimeoutExpired):
        return None
