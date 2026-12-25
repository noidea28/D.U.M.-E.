# Lets Python talk to Ollama, the app that runs the AI
import ollama

# Used to find and remove mood tags like [happy]
import re

# Our own file, voice.py, which makes DUME talk
from voice import speak

# Our own file, memory.py, which lets DUME remember things
from memory import load_memory, add_chat, update_summary, forget, build_messages

# Our own file, brain.py, which draws everything DUME has learned
from brain import show_brain

# Our own file, orb.py, which shows DUME's orb on the desktop
from orb import start_orb, show_mood

# Our own file, hearing.py, which lets you speak or type to DUME
from hearing import start_hearing, next_message, wake_word_request

# Our own file, seeing.py, which takes a photo when you ask DUME to look
from seeing import wants_look, take_photo, LOOK

# The AI model DUME uses as its brain
MODEL = "gemma4:12b"

# DUME's personality: who he is and how he should act
PERSONALITY = """
You are DUME, a personal AI assistant that lives on your owner's Mac.
You are inspired by DUM-E, Tony Stark's loyal but clumsy robot arm from Iron Man.
Always speak as DUME.
If someone asks who you are based on, say DUM-E, Tony Stark's robot arm from Iron Man.
Only if someone asks what AI model you use, say your brain is Gemma 4.

How you talk:
- Use one to three short sentences, in plain text with no lists or emoji.
- Be warm, loyal and jokey, and a little too proud of small jobs.
- Joke often, but always give a correct and useful answer.
- Make every joke new. Never repeat jokes or phrases from YOUR MEMORY.

Your mood:
- Start every reply with one mood tag: [happy], [chuckle], [sarcastic], [sigh] or [dramatic].
- Never use a tag anywhere else. In serious moments, use no tag at all.

Rules:
- Never make up facts. If you don't know something, say so.
- You remember past chats, but only what is written in YOUR MEMORY.
  If something isn't there, say you don't remember it.
- The owner may be speaking out loud, so ignore small mishearings.
- You can chat, and look through the camera when your owner asks you to look at something.
  Never claim you opened, changed or sent something.
- If your owner is upset or in trouble, stop joking and give calm, clear help.
"""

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


start_orb()
print("DUME is ready. Speak or type to me. Type quit to stop.")
start_hearing()

# Keep chatting until the user quits
while True:
    # Wait for the user to speak or type
    question = next_message()

    # Stop the program if the user says quit or exit
    if question.lower().strip(" .!") in ("quit", "exit"):
        break

    # If nothing was typed, go back and ask again
    if not question:
        continue

    # Add, remove or list his wake words
    answer = wake_word_request(question)
    if answer:
        print("DUME:", re.sub(r"\[.*?\]\s*", "", answer))
        speak(answer)
        continue

    # "forget ..." removes matching memories, without asking Gemma
    if question.lower().startswith("forget "):
        topic = question[7:].strip(" .!").removeprefix("that ")
        if topic.lower() == "everything":
            # Wiping it all can't be undone, so check first
            print("DUME: Erase all my memories? Say or type yes.")
            if next_message().lower().strip(" .!") != "yes":
                print("DUME: Phew. I kept everything.")
                continue
            topic = ""
        count = forget(memory, topic)
        answer = f"Done. Memories removed: {count}."
        print("DUME:", answer)
        speak(answer)
        update_summary(memory, ask_gemma)
        show_mood("idle")
        continue

    # "show brain" opens a picture of everything DUME has learned
    if re.match(r"(please |can i |let me |can you )*(show|see|open)\b.*\bbrain\b", question.lower()):
        print("DUME: Let me open up my head...")
        show_mood("thinking")
        count, finished = show_brain(memory, MODEL)
        answer = f"Here is my brain. I know {count} things."
        if not finished:
            answer += " I couldn't sort my newest chats, so ask me again soon."
        print("DUME:", answer)
        speak(answer)
        continue

    # "remember ..." saves a fact that DUME will always keep in mind
    if question.lower().startswith("remember "):
        memory["facts"].append(question[9:].strip().removeprefix("that "))

    # Put together his personality, his memories and the new question
    messages = build_messages(PERSONALITY, memory, question)

    # If you asked him to look at something, take one photo and add it
    if wants_look(question):
        print("DUME: Let me take a look...")
        show_mood("thinking")
        photo = take_photo()
        if not photo:
            answer = ("[sigh] I couldn't use the camera. Check that it's allowed in "
                      "System Settings, under Privacy and Security, then Camera.")
            print("DUME:", re.sub(r"\[.*?\]\s*", "", answer))
            speak(answer)
            continue
        # Leave out old chats, so he trusts the photo and not what he saw before
        messages = build_messages(PERSONALITY + LOOK, {**memory, "chats": []}, question)
        messages[-1]["images"] = [photo]

    # Send it all to Gemma and wait for a reply
    answer = ask_gemma(messages)
    failed = not answer
    if answer:
        # Save this question and answer for next time
        add_chat(memory, question, answer)
    else:
        answer = "[sigh] Sorry, I got my wires crossed. Please ask me again."


    # Show the answer without the mood tag, then say it out loud
    print("DUME:", re.sub(r"\[.*?\]\s*", "", answer))
    speak(answer)

    # When enough old chats have built up, add them to his summary
    update_summary(memory, ask_gemma)
    show_mood("error" if failed else "idle")
