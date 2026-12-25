# Finds your documents and gets the words out of them
import re
import subprocess
import zipfile
from pathlib import Path
from xml.etree import ElementTree

# Our own file, macprograms.py, which builds the small PDF program
from macprograms import get_program

HOME = Path.home()

# DUME may only open these kinds of file. Programs and scripts are left out on
# purpose, because opening one of those would run it.
SAFE_FILES = {".pdf", ".doc", ".docx", ".pages", ".txt", ".rtf", ".md", ".odt", ".ppt", ".pptx", ".key",
              ".xls", ".xlsx", ".numbers", ".csv", ".jpg", ".jpeg", ".png", ".heic", ".gif",
              ".mp3", ".m4a", ".wav", ".mp4", ".mov", ".epub"}

# Files DUME can read. Reading code is fine, because that never runs it.
CODE = {".py", ".js", ".ts", ".html", ".css", ".java", ".c", ".cpp", ".h", ".cs", ".swift", ".m",
        ".rb", ".go", ".rs", ".php", ".sql", ".lua", ".json"}
WORD_FILES = {".doc", ".docx", ".rtf", ".odt"}
READABLE = {".pdf", ".pptx", ".txt", ".md", ".csv"} | WORD_FILES | CODE

# Folders that are never searched
SKIP = ("/DUME-", "/node_modules/", "/site-packages/", "/.", "/Library/")


def run(*command):
    # Run a Mac command. Each part is passed separately, so words from the AI
    # can never turn into a new command.
    done = subprocess.run(command, capture_output=True, text=True, timeout=30)
    if done.returncode:
        raise RuntimeError(done.stderr.strip()[:200] or "it didn't work")
    return done.stdout.strip()


# Words that say what kind of file it is. They help to choose, but the file's
# name doesn't have to contain them ("my fire of london essay").
KIND_WORDS = {"essay", "notes", "note", "code", "program", "script", "homework", "project", "powerpoint",
              "presentation", "slides", "worksheet", "pdf", "word", "report", "coursework", "work", "python"}
SMALL_WORDS = {"my", "the", "file", "a", "an", "document", "about", "on", "dot", "of", "for", "in", "and", "to"}


def find_file(name, kinds):
    # Find the file whose name fits these words best, choosing the newest if it's a
    # draw. Also says how many fitted equally well.
    words = {w for w in re.findall(r"[a-z0-9]+", name.lower()) if w not in SMALL_WORDS}
    main = words - KIND_WORDS or words
    if not main:
        return None, 0
    search = " || ".join(f"kMDItemDisplayName == '*{word}*'cd" for word in sorted(main))
    scores = {}
    for folder in ("Documents", "Desktop", "Downloads", "PycharmProjects"):
        if (HOME / folder).exists():
            for line in run("mdfind", "-onlyin", str(HOME / folder), search).splitlines():
                file = Path(line)
                inside = line.removeprefix(str(HOME))
                if file.suffix.lower() not in kinds or not file.is_file() or any(s in inside for s in SKIP):
                    continue
                matched = sum(word in file.name.lower() for word in main)
                # At least half of the important words must be in the name
                if matched * 2 >= len(main):
                    scores[file] = (matched, sum(word in file.name.lower() for word in words))
    if not scores:
        return None, 0
    best = [file for file, score in scores.items() if score == max(scores.values())]
    return max(best, key=lambda file: file.stat().st_mtime), len(best)


def get_text(file):
    # Get the words out of a file. Raises ValueError if it can't be read.
    kind = file.suffix.lower()
    if file.stat().st_size > 60_000_000:
        raise ValueError("it's too big to read")
    if kind == ".pdf":
        done = subprocess.run([get_program("pdftext"), str(file)], capture_output=True, timeout=60)
        if done.returncode:
            raise ValueError("the PDF is locked or broken")
        text = done.stdout.decode("utf-8", "replace")
    elif kind in WORD_FILES:
        text = run("textutil", "-convert", "txt", "-stdout", str(file))
    elif kind == ".pptx":
        text = read_slides(file)
    else:
        text = file.read_text(encoding="utf-8", errors="replace")
    text = re.sub(r"[ \t]+\n", "\n", re.sub(r"\n{3,}", "\n\n", text)).strip()
    if len(text) < 20:
        raise ValueError("it has no words in it. It may be a scan or only pictures")
    return text


def read_slides(file):
    # A PowerPoint file is really a zip full of small text files
    slides = []
    with zipfile.ZipFile(file) as pack:
        names = [n for n in pack.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
        for name in sorted(names, key=lambda n: int(re.findall(r"\d+", n)[0])):
            words = [e.text for e in ElementTree.fromstring(pack.read(name)).iter() if e.tag.endswith("}t") and e.text]
            slides.append(f"Slide {len(slides) + 1}: " + " ".join(words))
    return "\n".join(slides)
