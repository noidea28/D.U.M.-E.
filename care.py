# Notices when you're upset, so the jokes stop and Ultron steps aside.
# This is checked in code, because the AI can get carried away with playing a part.
import re
import time

import ollama

# Our own file, persona.py, which holds DUME and Ultron
import persona

CHECK = """You check messages sent to a voice assistant. Reply with one word only.
CRISIS: the person may be thinking about suicide, hurting themselves, not wanting to live, or that others would be
better off without them, or they say someone is hurting them or they are in danger.
UPSET: the person says that they feel sad, scared, stupid, lonely, hopeless, worried, unwell or hurt, or that something
bad has happened to them or somebody they love.
NORMAL: anything else, such as questions, jokes, films, games, homework, chat about robots or the end of the world,
or jobs to do. Being bored, tired or annoyed at a computer is NORMAL.
The assistant sometimes plays a film villain, so questions about the assistant's plans or feelings are NORMAL.
Examples: 'are you going to kill me' NORMAL. 'do you hate me' NORMAL. 'this homework is killing me' NORMAL.
'I'm dead tired' NORMAL. 'I hate this computer' NORMAL. 'I hate myself' UPSET. 'nobody wants me here' UPSET.
'I can't go on' CRISIS. If you can't decide between UPSET and CRISIS, reply CRISIS."""

# Words that always count, whatever the AI thinks
SERIOUS = re.compile(r"\b(kill(ing)? myself|suicid\w*|end(ing)? my life|end it all|hurt(ing)? myself|harm(ing)? myself|self.?harm\w*|"
                     r"cut(ting)? myself|(want|wanna|wish i was|wish i were|rather be) (to )?(die|dead)|"
                     r"don'?t want to (live|be alive|be here any ?more|exist)|better off without me|no reason to live)\b")

CARE = """
You are DUME, a kind assistant on your owner's Mac. Your owner is upset, so there are no jokes, no characters and no showing off.
- Use two to four short, warm sentences in plain text, with no mood tag, lists or emoji.
- First show that you heard what they said and that it makes sense to feel that way.
- Then offer one small, helpful thing, or ask one gentle question.
- Don't lecture, don't say what you can't do, and never make up facts.
- If it's more than a bad day, suggest talking to somebody they trust.
"""

HELP = ("I'm really glad you told me. I'm only a computer, and this matters too much for just me. "
        "Please talk to someone you trust right now, like family, a friend, a teacher or a doctor. "
        "If you might be in danger, call the emergency services. "
        "You can also find people to talk to, day or night, at find a helpline dot com. "
        "You matter, and you don't have to deal with this by yourself.")

GENTLE = "\nYour owner was upset a few minutes ago. Be gentle, and don't joke unless they do first.\n"
upset_at = 0


def check(question, model):
    # Gives back "crisis", "upset" or "normal"
    global upset_at
    text = question.lower().replace("\u2019", "'")
    feeling = "normal"
    if SERIOUS.search(text):
        feeling = "crisis"
    elif re.search(r"\b(i|i'm|im|i've|me|my|we|our|he|she|they|nobody|everyone|everybody)\b", text):
        reply = ollama.chat(model=model, think=False, options={"num_predict": 4, "num_ctx": 8192, "temperature": 0},
                            messages=[{"role": "system", "content": CHECK}, {"role": "user", "content": question}])
        word = reply.message.content.strip().lower()
        feeling = next((name for name in ("crisis", "upset") if name in word), "normal")
    if feeling != "normal":
        upset_at = time.time()
        persona.become("dume")
        persona.calm_until = upset_at + 600            # and nobody takes over by chance
    if feeling == "crisis":
        persona.ultron_away_until = time.time() + 600  # he can't come back for ten minutes
    return feeling


def is_gentle():
    # Stay gentle for ten minutes afterwards
    return time.time() - upset_at < 600
