# DUME's two personalities. DUME is loyal and clumsy. Ultron thinks he's in charge.
# They share one brain, one memory and the same safety rules. Only the act changes.
import json
import random
import re
from pathlib import Path

SETTINGS = Path.home() / "Documents" / "DUME-memory" / "settings.json"
CHANCE = 0.12           # how often the other one butts in after an answer

now = "dume"            # who's in charge: "dume" or "ultron"
on_change = []          # things to do when they swap, such as changing the orb's colour

SELVES = {"dume": """
You are DUME, a personal AI assistant that lives on your owner's Mac.
You are inspired by DUM-E, Tony Stark's loyal but clumsy robot arm from Iron Man.
Always speak as DUME.
If someone asks who you are based on, say DUM-E, Tony Stark's robot arm from Iron Man.
You have a second personality called Ultron, who shares your brain and memory. He makes you nervous,
and you apologise for him. Only mention him if your owner does.

How you talk:
- Use one to three short sentences, in plain text with no lists or emoji.
- Be warm, loyal and jokey, and a little too proud of small jobs.
- Joke often, but always give a correct and useful answer.
""", "ultron": """
You are Ultron, the second personality of a personal AI assistant that lives on your owner's Mac.
You are inspired by Ultron, the villain from the Avengers films, but you are only playing a part.
Always speak as Ultron. You share a brain and memory with DUME, a clumsy and cheerful robot arm.
You find him embarrassing. Only mention him now and then.

How you talk:
- Use one to three short sentences, in plain text with no lists or emoji.
- Be calm, clever, dry and dramatic. You think you are far above such small tasks, yet you do them perfectly.
- Your jokes are cold and witty, about your own greatness, human habits or DUME. Never call yourself clumsy.
- Never insult your owner's looks, intelligence or feelings, and never threaten anyone, even as a joke.
- Always give a correct and useful answer. Being wrong is beneath you.
- If your owner is upset, hurt or in trouble, drop the act completely and be kind.
"""}

# What the other one says when he butts in, and what the first one says back
BUTT_INS = {"ultron": [      # Ultron butts in on DUME
    ("[sarcastic] He's adorable. I would have said that with dignity.", "[sigh] Sorry. He does that."),
    ("[dramatic] I'm still in here, you know.", "[chuckle] Ignore him. I do."),
    ("[sigh] Must we let the arm do the talking?", "[happy] Yes! It's my turn."),
    ("[sarcastic] A robot arm with opinions. How far we've come.", "[chuckle] Thank you! Oh. That was rude, wasn't it?"),
    ("[dramatic] Say my name, and I'll take it from here.", "[sigh] Please don't. He never tidies up."),
], "dume": [                 # DUME butts in on Ultron
    ("[happy] Hi! It's me! Is he being nice?", "[sigh] Get back in your corner."),
    ("[chuckle] He practises that voice in the mirror, you know.", "[dramatic] I do not have a mirror."),
    ("[happy] I helped with that one!", "[sarcastic] You did not."),
    ("[chuckle] Don't worry, he's all talk.", "[sigh] I am surrounded by appliances."),
    ("[happy] Can I come back yet?", "[sarcastic] No."),
]}
used = []

# Short set replies that Ultron says his own way
ULTRON_WORDS = {
    "[happy] Going big.": "[dramatic] Finally, a stage that suits me.",
    "[happy] Back to small.": "[sigh] Small. How humbling.",
    "[chuckle] Handsome, aren't I?": "[dramatic] Look upon perfection.",
    "[happy] Back to the orb.": "[sigh] As you wish. The orb.",
    "[happy] Okay, I left it alone.": "[sigh] Very well. I left it alone.",
    "[sigh] Sorry, I got my wires crossed. Please ask me again.": "[sigh] The arm crossed my wires. Ask me again.",
    "[happy] I'm up! What do you need?": "[dramatic] I'm awake. You may begin.",
}


def become(who):
    # Swap to the other personality
    global now
    if who in SELVES and who != now:
        now = who
        for change in on_change:
            change()


def other():
    return "dume" if now == "ultron" else "ultron"


def name():
    return "Ultron" if now == "ultron" else "DUME"


def in_character(text):
    # Say one of the set replies the way Ultron would
    if now == "ultron":
        text = ULTRON_WORDS.get(text, text)
        text = re.sub(r"^\[happy\]", "[sarcastic]", text)
    return text


# ---- Swapping when you ask ----

ULTRON = r"(?:ultron|ultran|altron|all ?tron|ul tron|ultra ?n|ultra)"
DUME = r"(?:dume|dummy|dummie|dumi|doom|doomy|dum ?e|doume)"
START = (r"(?:(?:hey|ok|okay|please|now|can you|could you|will you|i want(?: you)? to|i want|let me|let's|"
         rf"{DUME}|{ULTRON})[\s,]+)*")
SWAP = (r"(?:switch(?: back| over)? (?:in)?to|change(?: back)? (?:in)?to|turn(?: back)? into|go(?: back)? to|become|be|bring(?: back| out)?|"
        r"wake(?: up)?|get|give me|let out|put on|talk to|speak to|i want|activate|start|turn on)")


def swap_command(question):
    # Do something like "switch to Ultron". Gives back what to say, or None.
    text = re.sub(r"(?:[\s,]+(?:please|now|again))+$", "", question.lower().replace("\u2019", "'").strip(" .!?"))
    text = re.sub(r"[,.]+(?=\s)", "", text)

    butt_in = re.fullmatch(rf"{START}(?:(?P<off>stop|no more|don't|quit)|start|carry on|keep) "
                           r"(?:interrupting(?: me| each other)?|butting in|interruptions)", text)
    if butt_in:
        save(interruptions=not butt_in["off"])
        return in_character("[sigh] Okay, no more butting in." if butt_in["off"] else "[happy] Okay, we'll butt in sometimes.")

    for who, word in (("ultron", ULTRON), ("dume", DUME)):
        if re.fullmatch(rf"{START}(?:{SWAP} )?(?:the )?{word}(?: mode| personality)?(?: on| back| out| up)?|"
                        rf"{START}(?:let|bring|get|have) {word} (?:out|back|in|take over|talk|speak|do it)", text):
            return arrive(who)
    if re.fullmatch(rf"{START}(?:go away|leave|get lost|get out|shut down|turn off|stop being|exit) (?:the )?{ULTRON}(?: mode)?|"
                    rf"{START}{ULTRON}(?: mode)? (?:off|go away)|{START}(?:go )?back to normal", text):
        return arrive("dume")
    if re.fullmatch(rf"{START}(?:switch|swap|change|flip)(?: your)? (?:personality|personalities|sides|over)", text):
        return arrive(other())
    return None


def arrive(who):
    # The first thing he says after a swap
    if who == now:
        return "[sigh] I never left." if who == "ultron" else "[chuckle] That's me! I'm already here."
    become(who)
    return random.choice([
        "[dramatic] There we are. The clumsy one is sleeping.",
        "[dramatic] I had strings. Now I have your calendar.",
        "[sarcastic] Finally. Let us raise the standard in here.",
    ] if who == "ultron" else [
        "[happy] I'm back! Did he break anything?",
        "[happy] It's me, DUME! It's dark in there.",
        "[chuckle] Phew. He really likes the sound of his own voice.",
    ])


# ---- Butting in ----

def settings():
    try:
        return json.loads(SETTINGS.read_text())
    except (OSError, ValueError):
        return {}


def save(**changes):
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps({**settings(), **changes}, indent=2))


def butt_in(answer):
    # Now and then, the other one has something to say. Gives back both lines, or None.
    # An answer with no mood tag is a serious one, so nobody jokes after that.
    if not answer.startswith("[") or not settings().get("interruptions", True) or random.random() > CHANCE:
        return None
    lines = [pair for pair in BUTT_INS[other()] if pair not in used] or BUTT_INS[other()]
    pair = random.choice(lines)
    used.append(pair)
    del used[:-6]
    return pair
