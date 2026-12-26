import os
import sys

# Our own file, onlyone.py, which stops two DUMEs running at once
from onlyone import claim
if not claim():
    sys.exit("DUME is already running, so this one will stop.")

# Lets Python talk to Ollama, the app that runs the AI
import ollama

# Used to find and remove mood tags like [happy]
import re
import time
from datetime import datetime

# Our own file, voice.py, which makes DUME talk
from voice import speak

# Our own file, memory.py, which lets DUME remember things
from memory import load_memory, add_chat, update_summary, forget, build_messages

# Our own file, persona.py, which holds his two personalities: DUME and Ultron
import persona

# Our own file, care.py, which notices when you're upset
import care

# Our own file, brain.py, which draws everything DUME has learned
from brain import show_brain

# Our own file, orb.py, which shows DUME's orb on the desktop
from orb import close_hud, display_command, start_orb, show_mood

# Our own file, hearing.py, which lets you speak or type to DUME
from hearing import is_resting, on_stop, start_hearing, start_listening_now, next_message, wake_word_request

# Our own file, seeing.py, which takes a photo when you ask DUME to look
from seeing import wants_look, take_photo, LOOK

# Our own file, screen.py, which looks at your front window when you ask
import screen

# Our own file, web.py, which looks things up
from web import look_up, needs_web, read_page, wants_more

# Our own file, instant.py, for everyday commands that don't need the AI
from instant import instant

# Our own file, actions.py, which holds everything DUME may do on your Mac
from actions import TOOLS, do_action

# Our own file, daily.py, for the good morning brief
from daily import daily_brief, wants_brief

# Our own file, study.py, for reading files, quizzes and revision notes
import study

# Our own file, pilot.py, which clicks and types in apps for you
from youtube import wants_youtube
from pilot import OTHER_SKILLS, is_false_claim, is_on, names_other_app, start_job, stop_pilot, wants_pilot

# The AI model DUME uses as its brain
MODEL = "gemma4:12b"

# The rest of his personality, the same for DUME and Ultron.
# Who they are and how they talk is in persona.py.
RULES = """
- Make every joke new. Never repeat jokes or phrases from YOUR MEMORY.
- Only if someone asks what AI model you use, say your brain is Gemma 4.

Your mood:
- Start every reply with one mood tag: [happy], [chuckle], [sarcastic], [sigh] or [dramatic].
- Never use a tag anywhere else. In serious moments, use no tag at all.

Rules:
- Never make up facts. If you don't know something, say so.
- You remember past chats, but only what is written in YOUR MEMORY.
  If something isn't there, say you don't remember it.
- The owner may be speaking out loud, so ignore small mishearings.
- You can chat, and look through the camera when your owner asks you to look at something.
- You can show a hologram face, or fill the screen, when your owner asks for your face or the full screen.
- You can look things up in the news and on Wikipedia, and read web pages.
  Your own knowledge is old. For anything recent, only trust what you just looked up.
- You can look at the window on your owner's screen when they ask about their screen.
- You can also open and close apps, open documents and websites, change the volume, control Spotify,
  check the weather, read the calendar, and add and read reminders.
  You can't add anything to the calendar, but you can offer a reminder instead.
- You can read your owner's emails and open draft emails, but you can never send one.
- You can control a few simple apps, and play videos on YouTube, but only when your owner starts by saying Pilot.
- You can read documents and code your owner names, quiz them, make revision notes,
  and explain text or errors they copied.
  Only say you did one of these if WHAT YOU JUST DID says it WORKED.
- If your owner is upset or in trouble, stop joking and give calm, clear help.
"""


def personality():
    # Who he is right now, and the rules he always follows
    return persona.SELVES[persona.now].rstrip() + "\n" + RULES.lstrip() + (care.GENTLE if care.is_gentle() else "")


# Load everything DUME remembers from last time
memory = load_memory()


def ask_gemma(messages):
    # Ask Gemma for a reply, and try once more if something goes wrong
    show_mood("thinking")
    for attempt in range(2):
        # think=False makes it answer faster, num_predict stops it rambling forever,
        # and num_ctx is how much it can read at once
        reply = ollama.chat(model=MODEL, messages=messages, think=False,
                            options={"num_predict": 600, "num_ctx": 8192})

        # Take just the text, without a stray code Gemma sometimes adds
        answer = reply.message.content.split("<channel|>")[-1].strip()
        if answer and reply.done_reason == "stop":
            return answer

    # Nothing usable came back
    return None


def choose_actions(question, memory):
    # Decide whether you asked for something to be done on the Mac. This step has
    # no personality or old jokes in it, so DUME can't just pretend he did it.
    last = memory["chats"][-1] if memory["chats"] else None
    before = f"Just before this, the owner said: {last['you']}\n" if last else ""
    if last and not last.get("outside"):
        # Words from a file or email are never shown here, where DUME picks an action
        before += f"The assistant answered: {last['dume']}\n"
    reply = ollama.chat(model=MODEL, think=False, tools=TOOLS, messages=[
        {"role": "system", "content":
            "You choose tools for a Mac assistant. Use tools only if the owner's new message "
            "asks for something to be done on the Mac right now. Use one tool for each thing they asked for. "
            "If they are chatting, asking a question, or want something none of the tools can do, "
            "don't use a tool and only write: NONE. Never use a different tool as a replacement.\n"
            "Email examples: 'any new emails' is list_emails. 'What did Sam want' is read_email. Just after an email, "
            "'tell him yes' or 'say I can't come' is draft_reply with which set to it."},
        {"role": "user", "content": f"It is now {datetime.now():%A %Y-%m-%d %H:%M}.\n" + before +
            "The owner's new message: " + question},
    ], options={"num_predict": 200, "num_ctx": 8192, "temperature": 0})
    return [(call.function.name, call.function.arguments)
            for call in reply.message.tool_calls or []][:4]


def web_was_last(memory):
    # Was the last thing he told you about from the web?
    return bool(memory["chats"] and memory["chats"][-1].get("outside") == "web")


def ask_owner(question):
    # Ask a yes or no question. Anything that isn't clearly yes means no.
    print(persona.name() + ":", question)
    speak(question)
    answer = next_message(answering=30).lower().strip(" .!,")
    return bool(re.match(r"(yes|yeah|yep|yup|sure|go ahead|do it|okay|ok)\b(?!.*\b(no|not|don't|stop|wait)\b)", answer))


def say(text):
    # Show something without its mood tag, and say it out loud
    text = persona.in_character(text)
    print(persona.name() + ":", re.sub(r"\[.*?\]\s*", "", text))
    speak(text)


# Let the quiz talk and listen
study.connect(say=say, listen=next_message, model=MODEL)

# Let your voice stop Pilot too
on_stop.append(stop_pilot)

# Waking him with "Hey Ultron" starts him as Ultron
persona.become(os.environ.get("DUME_WHO", "dume"))

start_orb()
persona.start_drifting(is_resting)
print("DUME is ready. Speak or type to me. Type quit to stop.")
start_hearing()

# When you woke him by voice, say hello so you know he's ready
if os.environ.get("DUME_APP"):
    say("[happy] I'm up! What do you need?")
    start_listening_now()

# Keep chatting until the user quits
while True:
    # Wait for the user to speak or type
    question = next_message(patient=is_on())

    # Stop the program if the user says quit or exit
    if question.lower().strip(" .!") in ("quit", "exit"):
        break

    # If nothing was typed, go back and ask again
    if not question:
        continue

    # Add, remove or list his wake words
    answer = wake_word_request(question)
    if answer:
        print(persona.name() + ":", re.sub(r"\[.*?\]\s*", "", answer))
        speak(answer)
        continue

    # Swap between DUME and Ultron
    answer = persona.swap_command(question)
    if answer:
        say(answer)
        continue

    # Change how he looks, or open the full-screen display
    answer = None if is_on() and wants_youtube(question) else display_command(question)
    if answer:
        say(answer)
        continue

    # Do everyday things like "volume 30" straight away
    # (in Pilot mode, "pause" may mean the YouTube video, so that goes to Pilot)
    answer = None if is_on() and wants_youtube(question) else instant(question)
    if answer is not None:
        if answer.startswith("[happy] Opening"):
            close_hud()  # so you can see what he opened
        if answer:
            print(persona.name() + ":", re.sub(r"\[.*?\]\s*", "", answer))
            speak(answer, keep=True)
        continue

    # "forget ..." removes matching memories, without asking Gemma
    if question.lower().startswith("forget "):
        topic = question[7:].strip(" .!").removeprefix("that ")
        if topic.lower() == "everything":
            # Wiping it all can't be undone, so check first
            if not ask_owner("That erases all my memories for good. Shall I?"):
                print(persona.name() + ": Phew. I kept everything.")
                continue
            topic = ""
        count = forget(memory, topic)
        answer = f"Done. Memories removed: {count}."
        print(persona.name() + ":", answer)
        speak(answer)
        update_summary(memory, ask_gemma)
        show_mood("idle")
        continue

    # "show brain" opens a picture of everything DUME has learned
    if re.match(r"(please |can i |let me |can you )*(show|see|open)\b.*\bbrain\b", question.lower()):
        print(persona.name() + ": Let me open up my head...")
        show_mood("thinking")
        close_hud()
        count, finished = show_brain(memory, MODEL)
        answer = f"Here is my brain. I know {count} things."
        if not finished:
            answer += " I couldn't sort my newest chats, so ask me again soon."
        print(persona.name() + ":", answer)
        speak(answer)
        continue

    # "remember ..." saves a fact that DUME will always keep in mind
    if question.lower().startswith("remember "):
        memory["facts"].append(question[9:].strip().removeprefix("that "))

    # If you sound upset, the act stops and DUME takes over, whoever was talking
    show_mood("thinking")
    feeling = care.check(question, MODEL)
    if feeling != "normal":
        answer = care.HELP if feeling == "crisis" else ask_gemma(
            build_messages(care.CARE, {**memory, "chats": memory["chats"][-1:], "summary": ""}, question)) or (
            "I'm sorry. That sounds really hard. Do you want to tell me more about it?")
        add_chat(memory, question, answer)
        say(answer)
        continue

    # Put together his personality, his memories and the new question
    messages = build_messages(personality(), memory, question)

    reading = emailing = watching = browsing = False

    # If you asked about your screen, look at the front window
    if screen.wants_screen(question):
        # Close the full-screen display first, or he'd only see himself
        close_hud()
        time.sleep(0.6)
        show_mood("thinking")
        picture, words, problem = screen.look_at_screen()
        if problem:
            say(problem)
            continue
        messages = build_messages(personality() + screen.LOOK, {**memory, "chats": []}, question)
        messages[-1]["content"] += "\n\nTHE WINDOW ON THE SCREEN\n" + words + "\nEND OF WINDOW"
        messages[-1]["images"] = [picture]
        reading = watching = True

    # If you asked him to look at something, take one photo and add it
    elif wants_look(question):
        print(persona.name() + ": Let me take a look...")
        show_mood("thinking")
        photo = take_photo()
        if not photo:
            answer = ("[sigh] I couldn't use the camera. If your Mac just asked you, click Allow "
                      "and ask me again. Otherwise, check Camera in Privacy and Security settings.")
            print(persona.name() + ":", re.sub(r"\[.*?\]\s*", "", answer))
            speak(answer)
            continue
        # Leave out old chats, so he trusts the photo and not what he saw before
        messages = build_messages(personality() + LOOK, {**memory, "chats": []}, question)
        messages[-1]["images"] = [photo]

    # If you didn't ask him to look, see if you want something done on the Mac
    else:
        show_mood("thinking")
        brief = wants_brief(question)
        job = wants_pilot(question)
        if job and not wants_youtube(job) and (names_other_app(job) or OTHER_SKILLS.search(job)):
            # Pilot can't do this one, but one of his normal skills might
            question, job = job, None
        if job is not None:
            # Pilot needs to see the screen, and so do you
            if job.lower() not in ("", "on", "off"):
                close_hud()

            # Pilot answers straight away when a job is done
            result, answer = start_job(job, MODEL, ask_owner)
            if answer:
                # Video titles are written by strangers, so they count as outside words
                # Switching Pilot mode on or off isn't remembered, so he can't copy it later
                if job.lower() not in ("", "on", "off"):
                    add_chat(memory, question, answer, outside=wants_youtube(job))
                say(answer)
                continue
        results = ([result] if job is not None else daily_brief() if brief else
                   [read_page(question)] if wants_more(question) and web_was_last(memory) else [
            do_action(name, details, ask_owner, question)
            for name, details in ([] if persona.about_himself(question) else choose_actions(question, memory))])

        # Don't let him answer from old knowledge when you've asked about now
        if not results and needs_web(question):
            results = [look_up(question)]

        # Get out of the way if he opened something
        if any(result.startswith("WORKED: opened") for result in results):
            close_hud()

        # If you said no, just say so (no jokes about what might have happened)
        if results and all(result.startswith("NOT DONE") for result in results):
            answer = "[happy] Okay, I left it alone."
            print(persona.name() + ":", re.sub(r"\[.*?\]\s*", "", answer))
            speak(answer)
            continue
        # When he has read a file, leave out old chats to make room for it
        reading = any("\nEND OF " in result for result in results)
        emailing = any("\nEND OF EMAIL" in result for result in results)
        browsing = any("\nEND OF WEB" in result for result in results)
        if reading:
            messages = build_messages(personality(), {**memory, "chats": []}, question)
        messages[-1]["content"] += "\n\nWHAT YOU JUST DID\n" + (
            "\n".join(results) + ("\nGive your owner their brief: a warm greeting, then the weather, calendar and reminders, "
             "then one short joke. Use up to eight short sentences. Skip any part that is empty."
             if brief else "\nNow answer what your owner asked, using what you read. Be correct and clear first and "
             "funny second. Use up to six short sentences. For code, name the line and say how to fix it."
             if reading else "\nTell your owner what happened in one or two short sentences.")
            if results else
            "Nothing. You didn't do, check or look up anything, so never say you did. "
            "Answer questions, sums and chat as normal. But if your owner wanted something "
            "done on the Mac, say you can't do that yet.")

    answer = ask_gemma(messages)
    if answer and is_false_claim(answer):
        answer = "[sigh] I haven't switched Pilot mode on. To do that, say: Pilot mode on."
    failed = not answer
    if answer:
        # Save this question and answer for next time
        # What's in your emails and on your screen isn't kept in his memory
        kept = ("[happy] I read you your email." if emailing else
                "[happy] I looked at your screen and helped with it." if watching else answer)
        add_chat(memory, question, kept, outside="web" if browsing else reading)
    else:
        answer = "[sigh] Sorry, I got my wires crossed. Please ask me again."


    # Show the answer without the mood tag, then say it out loud
    say(answer)

    # Now and then the other personality butts in, but never after something serious
    # Now and then he takes over completely, and stays until you swap back
    chatting = not (failed or reading or is_on())
    line = persona.take_over(answer) if chatting else None
    if line:
        say(line)
    lines = None if line or failed or reading or is_on() or care.is_gentle() else persona.butt_in(answer)
    if lines:
        for line in lines:
            persona.become(persona.other())
            say(line)

    # When enough old chats have built up, add them to his summary
    update_summary(memory, ask_gemma)
    show_mood("error" if failed else "idle")
