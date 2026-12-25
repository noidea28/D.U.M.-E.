# DUME's eyes: takes one photo, only when you ask him to look at something
import re
import subprocess
import sys
import tempfile
from pathlib import Path

# Our own file, macprograms.py, which builds the small camera program
from macprograms import get_program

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


def take_photo():
    # Take one photo and give it back, or None if the camera didn't work
    try:
        # The photo goes in a temporary folder that deletes itself straight away
        with tempfile.TemporaryDirectory() as folder:
            photo = Path(folder) / "photo.jpg"
            # The long wait is for the first time, when your Mac asks for permission
            done = subprocess.run([get_program("camera"), str(photo)],
                                  capture_output=True, text=True, timeout=80)
            if done.returncode == 0 and photo.exists():
                return photo.read_bytes()
            problem = done.stderr.strip()
    except subprocess.CalledProcessError as error:
        problem = "couldn't build the camera program: " + error.stderr.strip()[-300:]
    except (OSError, subprocess.TimeoutExpired) as error:
        problem = str(error)

    # The DUME app keeps these notes in DUME-memory/problems.txt
    print("Camera problem:", problem, file=sys.stderr, flush=True)
    return None
