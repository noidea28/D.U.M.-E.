# Builds DUME.app, which waits for a wake word without needing PyCharm.
# Run this once. Run it again only if you move the DUME folder.
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = Path(sys.argv[1] if len(sys.argv) > 1 else Path.home() / "Applications") / "DUME.app"

# A tiny program that runs starter.py. macOS needs a real app like this,
# so that it knows who is asking to use the microphone.
LAUNCHER = """
#include <signal.h>
#include <spawn.h>
#include <sys/wait.h>
#include <unistd.h>
extern char **environ;
static pid_t child;
static void stop(int s) { if (child > 0) kill(child, s); }
int main(void) {
    char *args[] = {PYTHON, STARTER, 0};
    signal(SIGTERM, stop);
    signal(SIGINT, stop);
    if (posix_spawn(&child, PYTHON, 0, 0, args, environ)) return 1;
    int status;
    while (waitpid(child, &status, 0) < 0) {}
    return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}
"""

ABOUT = {
    "CFBundleName": "DUME", "CFBundleDisplayName": "DUME", "CFBundleExecutable": "DUME",
    "CFBundleIdentifier": "local.dume.assistant", "CFBundleIconFile": "DUME",
    "CFBundlePackageType": "APPL", "CFBundleShortVersionString": "1.0",
    "LSUIElement": True,  # live in the menu bar, not the Dock
    # What macOS shows when it asks for your permission
    "NSMicrophoneUsageDescription": "DUME listens for his wake words. Nothing you say is recorded.",
    "NSCameraUsageDescription": "DUME takes one photo, only when you ask him to look at something.",
    "NSAppleEventsUsageDescription": "DUME controls Spotify and closes apps when you ask him to.",
    "NSCalendarsFullAccessUsageDescription": "DUME reads out your events when you ask. He never changes them.",
    "NSDocumentsFolderUsageDescription": "DUME's files and memory are kept in Documents.",
    "NSDesktopFolderUsageDescription": "DUME finds your files when you ask him to open one.",
    "NSDownloadsFolderUsageDescription": "DUME finds your files when you ask him to open one.",
}


def draw_icon(folder):
    # Use a picture of the orb as the app's icon
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QImage, QPainter
    from PySide6.QtWidgets import QApplication
    from orb_window import Orb

    app = QApplication([])
    orb = Orb()
    orb.grab()  # draws the orb once, so there is a picture to use
    picture = QImage(1024, 1024, QImage.Format_ARGB32_Premultiplied)
    picture.fill(0)
    paint = QPainter(picture)
    paint.setRenderHint(QPainter.Antialiasing)
    paint.setPen(Qt.NoPen)
    paint.setBrush(QColor(20, 13, 6))
    paint.drawRoundedRect(QRectF(100, 100, 824, 824), 185, 185)
    paint.setRenderHint(QPainter.SmoothPixmapTransform)
    paint.drawImage(QRectF(112, 112, 800, 800), orb.canvas)
    paint.end()
    icons = folder / "DUME.iconset"
    icons.mkdir()
    for size in (16, 32, 128, 256, 512):
        for scale, name in ((1, ""), (2, "@2x")):
            picture.scaled(size * scale, size * scale, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(
                str(icons / f"icon_{size}x{size}{name}.png"))
    subprocess.run(["iconutil", "-c", "icns", str(icons), "-o", str(folder / "DUME.icns")], check=True)
    return folder / "DUME.icns"


with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder)
    built = folder / "DUME.app" / "Contents"
    (built / "MacOS").mkdir(parents=True)
    (built / "Resources").mkdir()
    (built / "Info.plist").write_bytes(plistlib.dumps(ABOUT))
    shutil.copy(draw_icon(folder), built / "Resources")
    (folder / "launcher.c").write_text(LAUNCHER)
    subprocess.run(["clang", "-O2", f'-DPYTHON="{sys.executable}"', f'-DSTARTER="{HERE / "starter.py"}"',
                    str(folder / "launcher.c"), "-o", str(built / "MacOS" / "DUME")], check=True)
    subprocess.run(["codesign", "--force", "--sign", "-", str(built.parent)], check=True)

    # Replace an older copy of DUME.app, but nothing else
    if APP.exists():
        shutil.rmtree(APP)
    APP.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(built.parent, APP, symlinks=True)

print("Made", APP)
