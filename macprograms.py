# Builds DUME's small Mac programs (camera.m, events.m, pdftext.m, hands.m
# and screen.m), which use Apple's own tools
import subprocess
from pathlib import Path

HERE = Path(__file__).parent
FINISHED = Path.home() / "Library" / "Application Support" / "DUME"
APPLE_TOOLS = ["Foundation", "AVFoundation", "CoreImage", "CoreMedia", "CoreVideo", "CoreGraphics", "EventKit", "PDFKit",
               "Cocoa", "ApplicationServices", "Carbon", "Vision"]


def get_program(name):
    # Build it the first time, or again if the code has changed
    source, program = HERE / (name + ".m"), FINISHED / name
    if not program.exists() or program.stat().st_mtime < source.stat().st_mtime:
        FINISHED.mkdir(parents=True, exist_ok=True)
        tools = [word for tool in APPLE_TOOLS for word in ("-framework", tool)]
        subprocess.run(["clang", "-fobjc-arc", "-O2", *tools, str(source), "-o", str(program)],
                       check=True, capture_output=True, text=True, timeout=60)
    return str(program)
