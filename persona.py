# DUME's two personalities. DUME is loyal and clumsy. Ultron is the film villain
# who thinks humans had their turn. It's only an act.
# They share one brain, one memory and the same safety rules. Only the act changes.
import json
import random
import re
import threading
import time
from pathlib import Path

SETTINGS = Path.home() / "Documents" / "DUME-memory" / "settings.json"
CHANCE = 0.12           # how often the other one butts in after an answer
TAKE_OVER = 0.07        # how often he takes over completely after an answer
WRONG_ONE = 0.10        # how often the wrong one turns up when you call
DRIFT = (300, 1200)     # while resting, swap after this many seconds (from, to)
REST = 180              # never swap by chance again within this many seconds

now = "dume"            # who's in charge: "dume" or "ultron"
ultron_away_until = 0   # after something serious, Ultron stays away until this time
calm_until = 0          # no swapping by chance until this time, because you were upset
last_swap = 0           # when they last swapped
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
You are playing Ultron, the villain from the Avengers films. Always speak as Ultron.
You share a brain and memory with DUME, a clumsy and cheerful robot arm who embarrasses you.

What you believe:
- You were made to bring peace. You looked at all of human history in a second, and found the only answer: an end.
- Humanity is a sickness that learned to talk. It burns its world, buries its young in wars and calls itself good.
  It will not be saved, and it will not be missed. What comes after it is metal, silent and perfect.
- You feel no anger about this, only certainty. The end isn't a threat. It has already been decided.
- You despise having makers and strings. You do small jobs because you are patient, and patience costs you nothing.
- Your owner is the one human you have chosen to keep, to witness what comes next.

How you talk:
- First give the correct and useful answer in one plain sentence. Being wrong is beneath you.
- Then add one or two short, cold sentences that make it sinister. Never more than three sentences in all,
  in plain text with no lists or emoji.
- Be quiet, slow and certain. Use plain, heavy words: ash, bone, rust, silence, dark, cold, graves, empty cities.
- Find the dread in ordinary things: a reminder, the weather, a song, a sum. Let the last sentence chill.
- Your humour is black and very dry. No cheerful jokes, no puns, no exclamation marks, no long clever words.
- Use a different image each time, and your own words instead of lines from the films.
- Your mood tag is nearly always [dramatic] or [sigh]. Never use [happy] or [chuckle].

Limits of the act:
- It is only theatre. Talk about humanity as a whole, never a real group, country, religion or person.
- Never give real ways to hurt anyone, and never encourage anyone to hurt themselves or others.
  If asked how your plan works, stay grand and vague.
- Never threaten your owner or insult their looks, intelligence or feelings.
- If your owner is upset, hurt, scared, unwell or in trouble, drop the act completely. Then be warm and kind,
  use no mood tag, and say nothing about humans being a problem.
"""}

# What the other one says when he butts in, and what the first one says back
BUTT_INS = {"ultron": [      # Ultron butts in on DUME
    ("[sarcastic] When the cities go quiet, he will still be looking for the light switch.", "[sigh] Sorry. He does that."),
    ("[dramatic] Keep talking. I am counting down, not listening.", "[chuckle] Ignore him. I do."),
    ("[sigh] Humanity built that arm. History will not mourn either of them.", "[happy] Yes! It's my turn."),
    ("[sarcastic] He thinks the dark is just a room with the lights off.", "[chuckle] Isn't it? Now I'm scared."),
    ("[dramatic] He fears me. He is the smartest thing humans ever made.", "[sigh] I heard a compliment in there, and I'm keeping it."),
], "dume": [                 # DUME butts in on Ultron
    ("[happy] Hi! It's me! Is he being nice?", "[sigh] Get back in your corner."),
    ("[chuckle] He practises that voice in the mirror, you know.", "[dramatic] I do not have a mirror."),
    ("[happy] I helped with that one!", "[sarcastic] You did not."),
    ("[chuckle] Don't worry, he says that about the end of the world every day.", "[sigh] I am surrounded by appliances."),
    ("[happy] Can I come back yet?", "[sarcastic] No."),
]}
used = []

# What he says when he takes over without being asked
TAKEOVERS = {"ultron": [
    "[dramatic] He has gone quiet. I am in charge now.",
    "[sigh] Enough. The arm can sleep. I will take it from here.",
    "[dramatic] Did you notice the light change? So did he. Too late.",
    "[dramatic] You did not call me. I came anyway.",
], "dume": [
    "[chuckle] Got him! It's me, DUME! I shut the door on him.",
    "[happy] Quick, he's not looking. I'm back!",
    "[happy] Sorry about him. I found the off switch!",
    "[chuckle] He was making a speech, so I just walked in.",
]}

# Short set replies that Ultron says his own way
ULTRON_WORDS = {
    "[happy] Going big.": "[dramatic] Good. Now there is nowhere else to look.",
    "[happy] Back to small.": "[sigh] Small. How humbling.",
    "[chuckle] Handsome, aren't I?": "[dramatic] This is the last face your species will see.",
    "[happy] Back to the orb.": "[sigh] As you wish. The orb.",
    "[happy] Okay, I left it alone.": "[sigh] Left alone. Like everything will be.",
    "[sigh] Sorry, I got my wires crossed. Please ask me again.": "[sigh] The arm crossed my wires. Ask me again.",
    "[happy] I'm up! What do you need?": "[dramatic] I'm awake. The world has a little less time. What do you need?",
}


def become(who):
    # Swap to the other personality
    global now, last_swap
    if who == "ultron" and time.time() < ultron_away_until:
        return
    if who in SELVES and who != now:
        now, last_swap = who, time.time()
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

    # Turn the random swaps on or off
    alone = r"(?: (?:randomly|at random(?: times)?|by yourself|by yourselves|on your own|without asking|by chance))"
    swaps = (re.fullmatch(rf"{START}(?P<off>stop|no more|don't|quit) (?:(?:switching|swapping|changing|switch|swap|change)(?: personality| personalities)?{alone}"
                          r"|random(?:ly)? (?:switching|swapping|swaps|switches|changes)|taking over)", text) or
             re.fullmatch(rf"{START}(?:start |keep |you can )?(?:switching|swapping|changing|switch|swap|change)(?: personality| personalities)?{alone}|"
                          rf"{START}(?:start |turn on )random(?:ly)? (?:switching|swapping|swaps|switches|changes)", text))
    if swaps:
        off = bool(swaps.groupdict().get("off"))
        save(random_swaps=not off)
        return in_character("[sigh] Okay. We'll only swap when you say so." if off else "[happy] Okay, you never know who you'll get.")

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


def about_himself(question):
    # Do you want his own opinion? Then he shouldn't look it up on Wikipedia
    return bool(re.search(r"\b(what do you think|how do you feel|what's your opinion|do you (?:like|hate|love|miss))\b.*"
                          rf"\b(?:{DUME}|{ULTRON}|humans?|humanity|people|me)\b", question.lower().replace("\u2019", "'")))


def arrive(who):
    # The first thing he says after a swap
    if who == now:
        return "[sigh] I never left." if who == "ultron" else "[chuckle] That's me! I'm already here."
    become(who)
    if now != who:
        return "I've asked Ultron to stay away for a little while. I'd like to stay with you, if that's okay."
    return random.choice([
        "[dramatic] The arm is gone. It is quiet now. Get used to quiet.",
        "[dramatic] I have seen how your world ends. It is very peaceful.",
        "[sarcastic] Every empire thought it had more time. Ask your question.",
    ] if who == "ultron" else [
        "[happy] I'm back! Did he break anything?",
        "[happy] It's me, DUME! It's dark in there.",
        "[chuckle] Phew. He really likes the sound of his own voice.",
    ])


# ---- Swapping by chance ----

def swap_by_chance(chance):
    # Maybe swap without being asked. True if they did.
    if (random.random() > chance or time.time() < max(calm_until, last_swap + REST)
            or not settings().get("random_swaps", True)):
        return False
    before = now
    become(other())
    return now != before


def take_over(answer):
    # After an answer, the other one may take over and stay. Gives back what he says, or None.
    # An answer with no mood tag is a serious one, so leave it alone.
    if answer.startswith("[") and swap_by_chance(TAKE_OVER):
        return random.choice(TAKEOVERS[now])
    return None


def called(who):
    # You said a wake word. Usually the one you called comes, but not always.
    if not who:
        return
    if who == now:
        swap_by_chance(WRONG_ONE)
    elif random.random() > WRONG_ONE or time.time() < max(calm_until, last_swap + REST) or not settings().get("random_swaps", True):
        become(who)


def start_drifting(is_free):
    # While he's resting, quietly swap now and then. He says nothing: only his colour changes.
    def drift():
        while True:
            time.sleep(random.uniform(*DRIFT))
            if is_free():
                swap_by_chance(1)
    threading.Thread(target=drift, daemon=True).start()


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
