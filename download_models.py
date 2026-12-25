# Downloads DUME's voice and hearing (about 1.2 GB). Run this once.
# It's safe to run again: anything you already have is left alone.
import hashlib
import shutil
import tarfile
import tempfile
import urllib.request
from pathlib import Path

from huggingface_hub import snapshot_download

DOCUMENTS = Path.home() / "Documents"
VOICE = DOCUMENTS / "DUME-voice"
WAKE = DOCUMENTS / "DUME-hearing" / "wake"
WHISPER = DOCUMENTS / "DUME-hearing" / "whisper"
GEORGE = Path(__file__).parent / "voice" / "george.safetensors"

# The exact versions DUME was tested with
SPEECH = ("mlx-community/chatterbox-turbo-8bit", "2f2e21a03863f86a1274d1060dcc188e7cde77e1")
HEARING = ("mlx-community/whisper-large-v3-turbo-asr-4bit", "321a6ead9f6e0646bc8188a54d2a470e275c6b76")
WAKE_NAME = "sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01"
WAKE_FILE = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/{WAKE_NAME}.tar.bz2"
WAKE_CHECK = "f170013b4716e41b62b9bfd809687c207cef798ef9bc6534d524e17af9b6561a"


def get_model(model, folder):
    # Finished downloads are marked, so a broken one gets tried again
    done = folder / ".finished"
    if done.exists() or (folder / "model.safetensors").exists() and not (folder / ".cache").exists():
        print("  Already there:", folder)
        return False
    snapshot_download(model[0], revision=model[1], local_dir=folder)
    done.touch()
    return True


def get_voice():
    print("1 of 3: DUME's voice (about 700 MB)")
    if get_model(SPEECH, VOICE):
        # Swap the model's own voice for George, DUME's British one
        shutil.copy(GEORGE, VOICE / "conds.safetensors")


def get_whisper():
    print("2 of 3: understanding speech (about 470 MB)")
    get_model(HEARING, WHISPER)


def get_wake_words():
    print("3 of 3: wake words (about 18 MB)")
    if (WAKE / "joiner.onnx").exists():
        print("  Already there:", WAKE)
        return
    with tempfile.TemporaryDirectory() as folder:
        packed = Path(folder) / "wake.tar.bz2"
        urllib.request.urlretrieve(WAKE_FILE, packed)

        # Make sure it's exactly the file we expect before opening it
        if hashlib.sha256(packed.read_bytes()).hexdigest() != WAKE_CHECK:
            raise SystemExit("The wake word download was damaged or has changed. Please try again.")
        with tarfile.open(packed) as pack:
            pack.extractall(folder, filter="data")
        unpacked = Path(folder) / WAKE_NAME
        WAKE.mkdir(parents=True, exist_ok=True)
        for name in ("README.md", "bpe.model", "tokens.txt"):
            shutil.copy(unpacked / name, WAKE)
        for part in ("encoder", "decoder", "joiner"):
            shutil.copy(unpacked / f"{part}-epoch-12-avg-2-chunk-16-left-64.onnx", WAKE / f"{part}.onnx")


if __name__ == "__main__":
    get_voice()
    get_whisper()
    get_wake_words()
    print("All done! DUME can talk and listen.")
