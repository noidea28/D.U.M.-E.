# Setting up D.U.M.-E.

This takes about 30 minutes, and most of that is waiting for downloads. You'll copy a few commands into the **Terminal** app, one at a time.

## What you need

- **A Mac with an Apple chip** (M1 or newer). It won't work on Intel Macs or Windows.
- **Enough memory.** I built and tested it on an M5 Pro with 24 GB, on macOS 27. The AI alone uses about 10 GB, so I don't recommend it with less than 16 GB.
- **About 12 GB of free space**
- **Python 3.14**, the version I tested with. You can get it from [python.org](https://www.python.org/downloads/).

## 1. Install the basics

Apple's command line tools (choose **Install** if a window opens):

```bash
xcode-select --install
```

[Ollama](https://ollama.com/download), which runs the AI. Download it, open it once, then get D.U.M.-E.'s brain (about 8 GB):

```bash
ollama pull gemma4:12b
```

## 2. Get D.U.M.-E.

```bash
cd ~/Documents && git clone https://github.com/noidea28/D.U.M.-E..git DUME && cd DUME
```

Make a separate space for his Python packages, and install them:

```bash
python3.14 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

Download his voice and hearing (about 1.2 GB):

```bash
.venv/bin/python download_models.py
```

## 3. Say hello

```bash
.venv/bin/python main.py
```

Allow the **microphone** when your Mac asks. When you see "I can hear you now", say **"Hey Dume"** (like "dummy"), or type next to `You:`. The first answer takes a few extra seconds. Type `quit` to stop.

## 4. Start him by voice

This makes a small app that waits for his wake word, so you don't need Terminal any more:

```bash
.venv/bin/python make_app.py && open ~/Applications/DUME.app
```

A small ring appears in your menu bar. Say "Hey Dume", wait for the chime, and give him a few seconds to wake up.

To have him ready whenever you log in, add **DUME** in **System Settings → General → Login Items**. The app is in the **Applications** folder inside your home folder.

## Permissions

Your Mac asks for each of these the first time it's needed. You can say no to any of them, and only that feature stops working.

| Permission | What it's for |
|---|---|
| Microphone | Hearing you. Nothing you say is recorded |
| Documents, Desktop and Downloads | His own files, and finding documents you ask for |
| Camera | One photo when you ask him to look at something. It's deleted straight away |
| Screen Recording | Helping with the window you're using, only when you ask. Reopen the app after turning this on |
| Calendars | Reading out your events. He can't change them |
| Automation | Controlling Spotify, adding reminders, closing apps, and reading email and opening drafts in Apple's Mail app. He can't send email |
| Accessibility | Pilot, which clicks and types for you. This is a powerful permission, so only turn it on if you want Pilot |

## Things to say

- "What's the weather like?" (he asks for your town the first time)
- "Good morning"
- "What's in the news?", then "Tell me more about the second one"
- "Who won the Formula 1 this year?"
- "Remind me to do my homework at 6"
- "What am I holding?"
- "What does this error on my screen mean?"
- "Quiz me on my science notes"
- "Any new emails?" (needs your account in Apple's Mail app)
- "Remember my favourite colour is green", then "Show me your brain"
- "Add the wake word hello robot"
- "Pilot, open Calculator and add 12 and 30"
- "Pilot mode on", then one job after another, then "Pilot mode off"
- "Pilot, find a video about black holes on YouTube and play it" (uses Safari)
- "Open the HUD" to fill the screen (press Esc to close it)
- "Show me your face", then "Back to the orb"
- "Hey Ultron" or "Switch to Ultron", then "Switch back to Dume"
- "Stop switching randomly" if you only want them to swap when you ask
- "Stop interrupting" if you don't want them butting in on each other
- "Be quiet" to interrupt him, and "quit" to send him to sleep

## If something goes wrong

| Problem | Try this |
|---|---|
| "Could not connect to Ollama" | Open the Ollama app |
| He can't hear you | Check **System Settings → Privacy & Security → Microphone**, then restart him |
| He misses "Hey Dume" | Say it a little slower and closer, or add your own wake word |
| He's slow | Close other big apps and plug your Mac in |
| Your battery drains quickly | Close the full-screen display when you're not using it |
| `open` gives error -600 | He's already running. Look for the ring in your menu bar |
| He stopped working after you moved the folder | Run `make_app.py` again |
| Something else | Look in `Documents/DUME-memory/problems.txt` |

## Your private files

These stay on your Mac, outside the project folder, so they can't end up on GitHub by accident:

- `Documents/DUME-memory`: your chats, facts, town and wake words
- `Documents/DUME-notes`: revision notes he makes for you

The internet is only used for the downloads above, the weather (only the town is sent), looking things up (only the search words are sent), and websites you ask him to open.

## Removing him

Choose **Quit** from the menu bar ring. Then delete `DUME`, `DUME-voice`, `DUME-hearing`, `DUME-memory` and `DUME-notes` from Documents, `DUME.app` from your home folder's Applications, and `Library/Application Support/DUME`. To remove the AI too:

```bash
ollama rm gemma4:12b
```
