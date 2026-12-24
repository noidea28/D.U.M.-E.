# DUME's voice: turns text into speech and plays it
import contextlib
import io
import logging
import os
import re
from pathlib import Path

# Stay offline and hide progress messages (must come before the imports below)
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TQDM_DISABLE"] = "1"
logging.disable(logging.WARNING)

import numpy as np
import sounddevice as sd
from mlx_audio.tts.utils import load_model

# The folder that holds George's voice
VOICE_FOLDER = Path.home() / "Documents" / "DUME-voice"

# Load the voice once, so every reply is quick
model = load_model(VOICE_FOLDER)


def split_text(text):
    # Cut a long answer into short pieces, only at the ends of sentences
    pieces = [""]
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        if len(pieces[-1]) > 60:
            pieces.append("")
        pieces[-1] = (pieces[-1] + " " + sentence).strip()
    return pieces


def speak(text):
    for piece in split_text(text):
        # Turn this piece into sound (the "with" line hides extra messages)
        with contextlib.redirect_stdout(io.StringIO()):
            parts = list(model.generate(text=piece, split_pattern=None))
        sound = np.concatenate([np.array(part.audio).reshape(-1) for part in parts])

        # Let the last piece finish, then play this one
        sd.wait()
        sd.play(sound, parts[0].sample_rate)

    # Wait until DUME has finished talking
    sd.wait()