# DUME's ears: waits for a wake word, then turns what you say into text.
# hearing.py starts this as a separate program. Nothing you say is saved.
import collections
import contextlib
import io
import json
import logging
import os
import queue
import re
import sys
import tempfile
import threading
from pathlib import Path

# Stay offline and hide extra messages (must come before the imports below)
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TQDM_DISABLE"] = "1"
os.environ["PYTHONWARNINGS"] = "ignore"
logging.disable(logging.WARNING)

import numpy as np
import sentencepiece
import sherpa_onnx
import sounddevice as sd
from mlx_audio.stt.utils import load_model

FOLDER = Path.home() / "Documents" / "DUME-hearing"
RATE = 16000            # sound samples each second
BLOCK = 1600            # listen in steps of a tenth of a second
QUIET_BLOCKS = 11       # this much quiet means you've finished talking
WAIT_BLOCKS = 60        # give up if you say nothing for this long
REPLY_BLOCKS = 80       # how long you have to answer without a wake word
ECHO_BLOCKS = 3         # skip the end of DUME's own voice before listening
LONGEST_BLOCKS = 300    # never listen for longer than 30 seconds
BEFORE_BLOCKS = 16      # keep a moment from before he woke up, so no words are lost

# The listener goes by sound, so try the different ways people say "Dume"
SOUNDS_LIKE = ["dummy", "doom", "doomy", "doo may"]


def send(event, text=""):
    # Send a message to hearing.py
    print(json.dumps({"event": event, "text": text}), file=sys.__stdout__, flush=True)


def make_listener(wake_words, stop_words):
    # Build the tiny listener that only knows our own words
    wake = FOLDER / "wake"
    pieces = sentencepiece.SentencePieceProcessor(model_file=str(wake / "bpe.model"))
    lines = []
    # The first number makes a word easier to hear, and so does a lower second one.
    # Stop words get more help, because DUME is talking over them.
    for kind, words, help_it in (("WAKE", wake_words, ":2.0 #0.2"), ("STOP", stop_words, ":3.0 #0.1")):
        for word in words:
            for sound in SOUNDS_LIKE if "dume" in word.lower() else [""]:
                spoken = word.lower().replace("dume", sound).upper()
                lines.append(" ".join(pieces.encode(spoken, out_type=str)) + f" {help_it} @{kind}")
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as file:
        file.write("\n".join(dict.fromkeys(lines)) + "\n")
        file.flush()
        return sherpa_onnx.KeywordSpotter(
            tokens=str(wake / "tokens.txt"), encoder=str(wake / "encoder.onnx"),
            decoder=str(wake / "decoder.onnx"), joiner=str(wake / "joiner.onnx"),
            keywords_file=file.name, num_threads=1)


def make_remover(wake_words):
    # Finds a wake word at the start of a sentence, however it was spelled
    patterns = []
    for word in wake_words:
        parts = [r"(?:d\w*|to)(?:\W+(?:may|me|e)\b)?" if part == "dume" else re.escape(part)
                 for part in word.lower().split()]
        patterns.append(r"\W+".join(parts))
    return re.compile(r"^.{0,12}?(?:\b(?:" + "|".join(patterns) + r")\b\W*)+", re.IGNORECASE)


def microphone():
    # Give out sound from the microphone, one block at a time
    blocks = queue.Queue()
    with sd.InputStream(samplerate=RATE, channels=1, blocksize=BLOCK, dtype="float32",
                        callback=lambda data, *rest: blocks.put(data[:, 0].copy())):
        while True:
            yield blocks.get()


class Ears:
    def __init__(self, wake_words, stop_words):
        self.stop_words = stop_words
        self.new_words = None                         # filled in when you change them
        self.use_words(wake_words)
        self.whisper = load_model(str(FOLDER / "whisper"))
        self.busy = False                             # True while DUME thinks or talks
        self.room = collections.deque(maxlen=50)      # how loud the room has been lately
        self.before = collections.deque(maxlen=BEFORE_BLOCKS)
        self.reply = False                            # True when you can answer straight away
        self.recording = None                         # None means waiting for a wake word

    def use_words(self, wake_words):
        # Start listening for these wake words
        self.listener = make_listener(wake_words, self.stop_words)
        self.remover = make_remover(wake_words)
        self.streams, self.blocks = [], 0

    def spot_word(self, block):
        # The listener can get stuck if it runs for long. So start a fresh one
        # every 0.4 seconds, let them overlap, and drop each after 2 seconds.
        if self.blocks % 4 == 0:
            self.streams = self.streams[-4:] + [self.listener.create_stream()]
        self.blocks += 1

        # Did somebody just say one of our words?
        for stream in self.streams:
            stream.accept_waveform(RATE, block)
            while self.listener.is_ready(stream):
                self.listener.decode_stream(stream)
                found = self.listener.get_result(stream)
                if found:
                    self.streams, self.blocks = [], 0
                    return found
        return ""

    def to_text(self, sound):
        with contextlib.redirect_stdout(io.StringIO()):
            text = self.whisper.generate(sound, language="en").text.strip()

        # Take the wake word off the front, and tidy up the first letter
        text = self.remover.sub("", text.replace("\u2019", "'"), count=1)
        return text[:1].upper() + text[1:]

    def start_recording(self, sound, wait, skip=0):
        # Get ready to write down what you say
        self.recording, self.wait, self.skip = sound, wait, skip
        self.talked = self.quiet = self.waited = 0

        # Anything clearly louder than the quiet parts of the room is speech
        room = float(np.percentile(self.room, 20)) if self.room else 0
        self.speech_level = max(0.004, 1.8 * room)

    def hear(self, block):
        # Handle the next tenth of a second of sound
        if self.new_words:
            self.use_words(self.new_words)
            self.new_words = None
        loudness = float(np.sqrt(np.mean(block ** 2)))

        # DUME just finished talking, so listen for your answer without a wake word
        if self.reply and not self.busy:
            self.reply = False
            self.start_recording([], REPLY_BLOCKS, ECHO_BLOCKS)
            send("wake")

        if self.recording is None:
            word = self.spot_word(block)
            if not self.busy:
                self.room.append(loudness)
            self.before.append(block)
            if word == "STOP" and self.busy:
                send("stop")
            elif word == "WAKE" and not self.busy:
                send("wake")
                self.start_recording(list(self.before), WAIT_BLOCKS)
            return

        # DUME started doing something else, so stop recording
        if self.busy:
            self.recording = None
            return

        if self.skip:
            self.skip -= 1
            return
        self.recording.append(block)
        self.waited += 1
        if loudness > self.speech_level:
            self.talked, self.quiet = self.talked + 1, 0
        else:
            self.quiet += 1

        finished = self.talked >= 2 and self.quiet >= QUIET_BLOCKS
        gave_up = self.talked < 2 and self.waited >= self.wait
        if finished or self.waited >= LONGEST_BLOCKS:
            text = self.to_text(np.concatenate(self.recording))
            send("heard" if text else "nothing", text)
        elif gave_up:
            send("nothing")
        else:
            return
        self.recording = None
        self.streams, self.blocks = [], 0


def main():
    settings = json.loads(sys.stdin.readline())
    ears = Ears(settings["wake_words"], settings["stop_words"])

    def read_messages():
        # hearing.py tells us when DUME is busy. When DUME closes, so do we.
        for line in sys.stdin:
            if line.startswith("{"):
                ears.new_words = json.loads(line)["wake_words"]
            else:
                # "reply" means DUME is free, and you can answer without a wake word
                ears.reply = line.strip() == "reply"
                ears.busy = line.strip() == "busy"
        os._exit(0)

    threading.Thread(target=read_messages, daemon=True).start()
    try:
        silent = 0
        for number, block in enumerate(microphone()):
            if number == 0:
                send("ready")
            # A blocked microphone sends perfect silence, which a real one never does
            silent = silent + 1 if not block.any() else 0
            if silent == 30:
                send("blocked")
            ears.hear(block)
    except sd.PortAudioError:
        send("blocked")


if __name__ == "__main__":
    main()
