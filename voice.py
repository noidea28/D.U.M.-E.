# DUME's voice: turns text into speech and plays it
import contextlib
import io
import logging
import os
import re
import subprocess
import tempfile
import threading
import time
import wave
from pathlib import Path

# Stay offline and hide progress messages (must come before the imports below)
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TQDM_DISABLE"] = "1"
logging.disable(logging.WARNING)

import numpy as np

# Our own file, persona.py, knows whether he's DUME or Ultron
import persona
from mlx_audio.tts.utils import load_model

# Our own file, orb.py, which moves the orb
from orb import show_mood, show_words

# Where the sounds of common replies are kept
SAVED = Path.home() / "Library" / "Application Support" / "DUME" / "sounds"

# The folder that holds George's voice
VOICE_FOLDER = Path.home() / "Documents" / "DUME-voice"

# Load the voice once, so every reply is quick
model = load_model(VOICE_FOLDER)

# The sound playing right now, and a switch that means "stop talking"
player = None
stopped = threading.Event()


def split_text(text):
    # Cut a long answer into short pieces, only at the ends of sentences
    pieces = [""]
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        if len(pieces[-1]) > 60:
            pieces.append("")
        pieces[-1] = (pieces[-1] + " " + sentence).strip()
    return pieces


def save_sound(sound, rate, file):
    # Save the sound as a WAV file
    with wave.open(str(file), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes((np.clip(sound, -1, 1) * 32767).astype(np.int16).tobytes())


def measure_loudness(sound, rate):
    # Measure how loud each moment is, from 0 to 1, so the orb can follow it
    step = rate // 30
    loud = [float(np.sqrt(np.mean(sound[i:i + step] ** 2))) for i in range(0, len(sound), step)]
    loudest = max(loud) or 1
    return [round(value / loudest, 2) for value in loud]


def stop_talking():
    # Go quiet straight away (hearing.py calls this when you say "Dume stop")
    stopped.set()
    if player:
        player.terminate()


def make_sound(text):
    # Turn some words into sound (the "with" line hides extra messages)
    with contextlib.redirect_stdout(io.StringIO()):
        parts = list(model.generate(text=text, split_pattern=None))
    sound, rate = np.concatenate([np.array(part.audio).reshape(-1) for part in parts]), parts[0].sample_rate
    return (make_ultron(sound, rate) if persona.now == "ultron" else sound), rate


def make_ultron(sound, rate):
    # Ultron's voice is George's, made deeper and slower, with a metal ring to it
    deep = np.interp(np.arange(0, len(sound) - 1, 0.79), np.arange(len(sound)), sound)
    room = np.concatenate([deep, np.zeros(int(0.12 * rate))])
    result = room.copy()

    # Very short echoes make it sound as if it comes from inside a metal shell
    for delay, strength in ((0.006, 0.34), (0.011, -0.26), (0.019, 0.20), (0.031, 0.13), (0.052, 0.08)):
        step = int(delay * rate)
        result[step:] += strength * room[:-step]
    # Make him as loud as George, without going over the top
    loud = np.sqrt(np.mean(sound ** 2)) / max(1e-6, np.sqrt(np.mean(result ** 2)))
    return (result * min(loud, 0.95 / max(1e-6, np.abs(result).max()))).astype(np.float32)


def saved_sound(text):
    # Where the sound for a short, common reply is kept, such as "Paused."
    name = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]
    return SAVED / (("ultron-" if persona.now == "ultron" else "") + name + ".wav")


def speak(text, keep=False):
    # keep means save the sound, so next time he can say it straight away
    global player
    text = persona.in_character(text)
    show_words(persona.now, text)
    if keep and not re.search(r"\d", text) and len(split_text(text)) == 1:
        file = saved_sound(text)
        if not file.exists():
            SAVED.mkdir(parents=True, exist_ok=True)
            sound, rate = make_sound(text)
            save_sound(sound, rate, file)
        with wave.open(str(file)) as wav:
            rate = wav.getframerate()
            sound = np.frombuffer(wav.readframes(wav.getnframes()), np.int16) / 32768
        stopped.clear()
        player = subprocess.Popen(["afplay", str(file)])
        show_mood("speaking", measure_loudness(sound, rate))
        player.wait()
        show_mood("idle")
        return
    player = None
    ends_at = 0
    stopped.clear()

    # Keep the sound files in a temporary folder that deletes itself afterwards
    with tempfile.TemporaryDirectory() as folder:
        for number, piece in enumerate(split_text(text)):
            sound, rate = make_sound(piece)
            file = Path(folder) / f"{number}.wav"
            save_sound(sound, rate, file)

            # Let the last piece finish, then play this one. The Mac's own player
            # runs separately, so getting the next piece ready can't cause static.
            if stopped.wait(max(0, ends_at - time.time())):
                break
            player = subprocess.Popen(["afplay", str(file)])
            show_mood("speaking", measure_loudness(sound, rate))

            # Work out when it will end, plus a short pause between sentences
            ends_at = time.time() + len(sound) / rate + 0.2

        # Wait until DUME has finished talking
        if player:
            player.wait()
    show_mood("idle")
