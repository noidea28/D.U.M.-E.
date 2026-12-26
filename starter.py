# Waits quietly for a wake word, then starts DUME. The DUME app runs this.
# It only knows the wake words: nothing you say is recorded or understood.
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

# Stay in the menu bar, with no Dock icon (must come before the imports below)
os.environ["QT_MAC_DISABLE_FOREGROUND_APPLICATION_TRANSFORM"] = "1"

import sounddevice as sd
from PySide6.QtCore import QPointF, QTimer, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from onlyone import LOCK, is_running
from orb_window import hide_from_dock
from wakewords import BLOCK, RATE, WordSpotter, get_wake_words

HERE = Path(__file__).parent
PROBLEMS = LOCK.parent / "problems.txt"
paused = threading.Event()
state = {"text": "Starting..."}


def wake_dume(who="dume"):
    # Start DUME, or Ultron if you called him, and write down any problems so they can be looked at
    if is_running():
        return
    subprocess.run(["afplay", "/System/Library/Sounds/Glass.aiff"])
    state["text"] = "DUME is awake"
    with open(PROBLEMS, "w") as problems:
        subprocess.Popen([sys.executable, str(HERE / "main.py")], cwd=HERE,
                         env={**os.environ, "DUME_APP": "1", "DUME_WHO": who}, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=problems)
    # Give him time to get going before checking on him again
    for _ in range(40):
        if is_running():
            break
        time.sleep(0.5)


def listen_until_woken():
    # Listen for a wake word. Gives back who you called, or nothing if we should stop.
    wake_words = get_wake_words()
    spotter = WordSpotter(wake_words)
    blocks = queue.Queue()
    silent = 0
    with sd.InputStream(samplerate=RATE, channels=1, blocksize=BLOCK, dtype="float32",
                        callback=lambda data, *rest: blocks.put(data[:, 0].copy())):
        for count in range(10 ** 9):
            block = blocks.get(timeout=10)
            silent = silent + 1 if not block.any() else 0
            state["text"] = ("I can't hear: allow the microphone" if silent > 30
                             else "Asleep. Say: " + wake_words[0])
            heard = spotter.hear(block)
            if heard:
                return "ultron" if heard == "WAKE-ULTRON" else "dume"
            # Once a second, see if you paused me or started DUME another way
            if count % 10 == 0 and (paused.is_set() or is_running()):
                return ""


def keep_listening():
    while True:
        if paused.is_set():
            state["text"] = "Not listening"
            time.sleep(0.5)
        elif is_running():
            # DUME is awake and has his own ears, so leave the microphone to him
            state["text"] = "DUME is awake"
            time.sleep(1)
        else:
            try:
                who = listen_until_woken()
                if who:
                    wake_dume(who)
            except (sd.PortAudioError, queue.Empty):
                state["text"] = "I can't use the microphone"
                time.sleep(5)


def draw_icon():
    # A small ring with a dot, like the orb. macOS colours it to match the menu bar.
    picture = QPixmap(44, 44)
    picture.fill(Qt.transparent)
    paint = QPainter(picture)
    paint.setRenderHint(QPainter.Antialiasing)
    paint.setPen(QPen(QColor("black"), 4))
    paint.drawArc(7, 7, 30, 30, 30 * 16, 300 * 16)
    paint.setBrush(QColor("black"))
    paint.drawEllipse(QPointF(22, 22), 5, 5)
    paint.end()
    icon = QIcon(picture)
    icon.setIsMask(True)
    return icon


def main():
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    hide_from_dock()

    menu = QMenu()
    status = menu.addAction("")
    status.setEnabled(False)
    menu.addSeparator()
    menu.addAction("Wake DUME now", lambda: threading.Thread(target=wake_dume, daemon=True).start())
    menu.addAction("Wake Ultron now", lambda: threading.Thread(target=wake_dume, args=("ultron",), daemon=True).start())
    pause = menu.addAction("Pause listening")
    pause.setCheckable(True)
    pause.toggled.connect(lambda on: paused.set() if on else paused.clear())
    menu.addAction("Quit", app.quit)

    tray = QSystemTrayIcon(draw_icon())
    tray.setContextMenu(menu)
    tray.show()

    refresh = QTimer()
    refresh.timeout.connect(lambda: status.setText(state["text"]))
    refresh.start(500)
    threading.Thread(target=keep_listening, daemon=True).start()
    code = app.exec()
    os._exit(code)


if __name__ == "__main__":
    main()
