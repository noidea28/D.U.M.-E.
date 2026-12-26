# DUME's wake words, and the tiny listener that spots them.
# Used by ears.py while DUME is running, and by starter.py while he's asleep.
import json
import tempfile
from pathlib import Path

import sentencepiece
import sherpa_onnx

# The wake words DUME starts with. Once you change them by asking him,
# your own list is kept in the DUME-memory folder and used instead.
WAKE_WORDS = ["hey dume", "wake up dume", "yo dume", "daddy's home", "hey ultron", "wake up ultron"]
MY_WORDS = Path.home() / "Documents" / "DUME-memory" / "wake_words.json"

FOLDER = Path.home() / "Documents" / "DUME-hearing"
RATE = 16000            # sound samples each second
BLOCK = 1600            # listen in steps of a tenth of a second

# The listener goes by sound, so try the different ways people say "Dume"
SOUNDS_LIKE = ["dummy", "doom", "doomy", "doo may"]
ULTRON_SOUNDS_LIKE = ["ultron", "ul tron", "all tron", "ultra", "ultran", "ul tran", "old tron", "all tran",
                      "altron", "ultrun", "ole tron"]
ULTRON_HELP = ":3.0 #0.1"   # his name is harder to hear, so it gets more help


def get_wake_words():
    # Use your own list if you've made one
    if MY_WORDS.exists():
        return json.loads(MY_WORDS.read_text())
    return list(WAKE_WORDS)


def make_listener(wake_words, stop_words):
    # Build the tiny listener that only knows our own words
    wake = FOLDER / "wake"
    pieces = sentencepiece.SentencePieceProcessor(model_file=str(wake / "bpe.model"))
    lines = []
    # The first number makes a word easier to hear, and so does a lower second one.
    # Stop words get more help, because DUME is talking over them.
    for kind, words, help_it in (("WAKE", wake_words, ":2.0 #0.2"), ("STOP", stop_words, ":3.0 #0.1")):
        for word in words:
            # Remember which of them you called, as WAKE-DUME or WAKE-ULTRON
            who = next((name for name in ("dume", "ultron") if name in word.lower()), "")
            tag = kind + "-" + who.upper() if who and kind == "WAKE" else kind
            for sound in {"dume": SOUNDS_LIKE, "ultron": ULTRON_SOUNDS_LIKE}.get(who, [""]):
                spoken = (word.lower().replace(who, sound) if who else word.lower()).upper()
                extra = ULTRON_HELP if tag == "WAKE-ULTRON" else help_it
                lines.append(" ".join(pieces.encode(spoken, out_type=str)) + f" {extra} @{tag}")
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as file:
        file.write("\n".join(dict.fromkeys(lines)) + "\n")
        file.flush()
        return sherpa_onnx.KeywordSpotter(
            tokens=str(wake / "tokens.txt"), encoder=str(wake / "encoder.onnx"),
            decoder=str(wake / "decoder.onnx"), joiner=str(wake / "joiner.onnx"),
            keywords_file=file.name, num_threads=1)


class WordSpotter:
    def __init__(self, wake_words, stop_words=()):
        self.listener = make_listener(wake_words, stop_words)
        self.restart()

    def restart(self):
        self.streams, self.blocks = [], 0

    def hear(self, block):
        # The listener can get stuck if it runs for long. So start a fresh one
        # every 0.4 seconds, let them overlap, and drop each after 2 seconds.
        if self.blocks % 4 == 0:
            self.streams = self.streams[-4:] + [self.listener.create_stream()]
        self.blocks += 1

        # Did somebody just say one of our words? Gives back
        # WAKE, WAKE-DUME, WAKE-ULTRON, STOP or nothing.
        for stream in self.streams:
            stream.accept_waveform(RATE, block)
            while self.listener.is_ready(stream):
                self.listener.decode_stream(stream)
                found = self.listener.get_result(stream)
                if found:
                    self.restart()
                    return found
        return ""
