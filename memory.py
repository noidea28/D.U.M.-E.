# DUME's memory: saves every chat, sums up the old ones, and searches them
import json
import re
from datetime import date, datetime
from pathlib import Path

# Our own file, persona.py, knows whether he's DUME or Ultron
import persona

# Kept outside the project folder, so it never goes on GitHub
MEMORY_FILE = Path.home() / "Documents" / "DUME-memory" / "memory.json"
BRAIN_PAGE = MEMORY_FILE.parent / "brain.html"

RECENT = 10  # how many of the newest chats DUME reads word for word
BATCH = 10   # how many old chats get added to the summary at a time
FOUND = 4    # how many matching old chats DUME can look up for a question

# Common words that don't help when searching old chats
SMALL_WORDS = set("""about again also been could dume does from have just know like
make more much please remember should some tell than that their them then there they
thing this want were what whats when where which will with would your you're""".split())


def load_memory():
    # Start with an empty memory, then fill in anything saved before
    memory = {"facts": [], "chats": [], "summary": "", "summarised": 0,
              "brain": [], "learned": 0}
    if MEMORY_FILE.exists():
        memory.update(json.loads(MEMORY_FILE.read_text()))
    return memory


def save_memory(memory):
    # Make the folder if it isn't there yet, then write the file
    MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    MEMORY_FILE.write_text(json.dumps(memory, indent=2, ensure_ascii=False))


def add_chat(memory, question, answer, outside=False):
    # Save one question and answer, with today's date. "outside" means the answer
    # came from a file or email, so it could contain somebody else's words.
    chat = {"date": str(date.today()), "you": question, "dume": answer}
    if persona.now != "dume":
        chat["who"] = persona.now
    if outside:
        chat["outside"] = outside
    memory["chats"].append(chat)
    save_memory(memory)


def chat_to_text(chat):
    # Write one chat as plain text, without the mood tag
    dume = re.sub(r"\[.*?\]\s*", "", chat["dume"])
    return f"({chat.get('date', 'no date')}) Owner: {chat['you']} | {chat.get('who', 'dume').upper()}: {dume}"


def update_summary(memory, ask):
    # Add old chats to the summary, one batch at a time ("ask" sends text to Gemma)
    while len(memory["chats"]) - memory["summarised"] >= RECENT + BATCH:
        start = memory["summarised"]
        batch = memory["chats"][start:start + BATCH]
        request = (
            "Update the summary of chats between an owner and their assistant, DUME.\n"
            "Keep everything useful about the owner: people, plans, dates, likes, "
            "problems and decisions. Leave out jokes and small talk.\n"
            "Only use what is written below. Use plain text, under 250 words.\n\n"
            "Summary so far:\n" + (memory["summary"] or "nothing yet") +
            "\n\nNew chats:\n" + "\n".join(chat_to_text(c) for c in batch) +
            "\n\nWrite only the updated summary."
        )
        summary = ask([{"role": "user", "content": request}])

        # If Gemma had a problem, keep the old summary and try again another time
        if not summary:
            return
        memory["summary"] = summary
        memory["summarised"] = start + BATCH
        save_memory(memory)


def get_words(text):
    # Pick out the useful words, for searching
    return set(re.findall(r"[a-z0-9']{4,}", text.lower())) - SMALL_WORDS


def search_chats(memory, question):
    # Find the older chats that share the most words with the question
    words = get_words(question)
    matches = []
    for number, chat in enumerate(memory["chats"][:-RECENT]):
        score = len(words & get_words(chat["you"] + " " + chat["dume"]))
        if score:
            matches.append((score, number))
    best = sorted(matches, reverse=True)[:FOUND]
    return [memory["chats"][number] for score, number in sorted(best, key=lambda m: m[1])]


def forget(memory, text):
    # Remove every fact and chat that mentions this text
    # (empty text matches everything, so it clears the whole memory)
    text = text.lower()
    before = len(memory["facts"]) + len(memory["chats"])
    memory["facts"] = [f for f in memory["facts"] if text not in f.lower()]
    memory["chats"] = [c for c in memory["chats"]
                       if text not in (c["you"] + " " + c["dume"]).lower()]

    # Clear the summary and brain too, so they get made again without this topic
    memory["summary"] = ""
    memory["summarised"] = 0
    memory["brain"] = []
    memory["learned"] = 0
    BRAIN_PAGE.unlink(missing_ok=True)
    save_memory(memory)

    # Tell main.py how many things were removed
    return before - len(memory["facts"]) - len(memory["chats"])


def build_messages(personality, memory, question):
    # Gather everything DUME remembers that could help with this question
    facts = "\n".join("- " + fact for fact in memory["facts"]) or "- none"
    found = "\n".join("- " + chat_to_text(c) for c in search_chats(memory, question))
    newest = "\n".join("- " + chat_to_text(c) for c in memory["chats"][-RECENT:])

    # Put it next to the question as notes (Gemma follows this best)
    notes = (
        f"YOUR MEMORY\nIt is now {datetime.now():%A %d %B %Y, %-I:%M %p}\n\n"
        "Facts your owner asked you to remember:\n" + facts +
        "\n\nSummary of your older chats:\n" + (memory["summary"] or "- none") +
        "\n\nOld chats that may help:\n" + (found or "- none") +
        "\n\nYour newest chats, oldest first:\n" + (newest or "- none") +
        "\n\nYOUR OWNER JUST SAID\n" + question
    )
    return [{"role": "system", "content": personality},
            {"role": "user", "content": notes}]
