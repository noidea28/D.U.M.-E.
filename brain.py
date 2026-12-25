# DUME's brain view: sorts what he has learned and shows it as a 3D picture
import json
import webbrowser
from pathlib import Path

import ollama

from memory import BRAIN_PAGE, save_memory

# The design of the page. The finished page has private memories in it,
# so it's saved next to the memory file and never goes on GitHub.
DESIGN = Path(__file__).parent / "brain.html"

BATCH = 10  # how many chats Gemma sorts at a time
GROUPS = ["People", "Plans", "Likes and hobbies", "School and work", "Health", "Other"]

# The exact shape Gemma's answer must have
SHAPE = {
    "type": "object",
    "properties": {"things": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "detail": {"type": "string"},
            "group": {"type": "string", "enum": GROUPS},
        },
        "required": ["name", "detail", "group"],
    }}},
    "required": ["things"],
}


def learn(memory, model):
    # Go through the chats DUME hasn't sorted yet, one batch at a time
    while memory["learned"] < len(memory["chats"]):
        start = memory["learned"]
        batch = memory["chats"][start:start + BATCH]

        # Only use the owner's words. "remember" facts are added separately.
        lines = [f"({c.get('date', 'no date')}) {c['you']}" for c in batch
                 if not c["you"].lower().startswith("remember ")]
        known = ", ".join(t["name"] for t in memory["brain"]) or "none"
        request = (
            "Below are messages an owner sent to their assistant.\n"
            "List the lasting things they reveal about the owner's life.\n"
            "- name: one to three words. For a person, use their real name if it is given\n"
            "- detail: one short sentence that only uses what the owner said, "
            "written to the owner as 'you'\n"
            "- group: People is for anyone they mention. Likes and hobbies is for food, "
            "fun, sport and dislikes. Health is only for medical things. "
            "School and work is for lessons, tests, results and jobs. "
            "Plans is for other things they will do or need.\n"
            "Don't leave out names, dates or numbers.\n"
            "Skip greetings, jokes and questions about facts or how things work. "
            "If there is nothing to learn, return an empty list.\n"
            f"Names already used (reuse one if it is the same thing): {known}\n\n"
            "Messages:\n" + "\n".join(lines)
        )
        if lines:
            try:
                reply = ollama.chat(
                    model=model, messages=[{"role": "user", "content": request}],
                    think=False, format=SHAPE,
                    options={"num_predict": 1200, "num_ctx": 8192, "temperature": 0.2})
                things = json.loads(reply.message.content)["things"]
            except (ValueError, KeyError):
                # The answer was unusable, so try these chats again next time
                return False
            for thing in things:
                add_thing(memory, thing)

        memory["learned"] = start + len(batch)
        save_memory(memory)
    return True


def add_thing(memory, thing):
    # Start the name with a capital letter
    thing["name"] = thing["name"][:1].upper() + thing["name"][1:]

    # Add to something DUME already knows, or save it as something new
    for old in memory["brain"]:
        if old["name"].lower() == thing["name"].lower():
            if thing["detail"] not in old["detail"]:
                old["detail"] += " " + thing["detail"]
            return
    memory["brain"].append(thing)


def show_brain(memory, model):
    # Sort any new chats, then build the page and open it in the browser
    finished = learn(memory, model)
    things = [{"name": fact[:28] + ("…" if len(fact) > 28 else ""),
               "detail": fact, "group": "Remember"} for fact in memory["facts"]]
    things += memory["brain"]
    data = {"things": things, "chats": len(memory["chats"]), "summary": memory["summary"]}

    # Swap "<" for a code, so nothing in a memory can act like part of the page
    text = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    BRAIN_PAGE.parent.mkdir(parents=True, exist_ok=True)
    BRAIN_PAGE.write_text(DESIGN.read_text().replace("/*DATA*/null", text))
    webbrowser.open(BRAIN_PAGE.as_uri())
    return len(things), finished
