# Lets Python talk to Ollama, the app that runs the AI
import ollama

# Used to find and remove mood tags like [happy]
import re

# Our own file, voice.py, which makes DUME talk
from voice import speak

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

Your mood:
- Start every reply with one mood tag: [happy], [chuckle], [sarcastic], [sigh] or [dramatic].
- Never use a tag anywhere else. In serious moments, use no tag at all.

Rules:
- Never make up facts. If you don't know something, say so.
- You can only chat for now. Never claim you opened, changed or sent something.
- If your owner is upset or in trouble, stop joking and give calm, clear help.
"""

# DUME's memory of this chat, starting with his personality
messages = [{"role": "system", "content": PERSONALITY}]

print("DUME is ready. Type quit to stop.")

# Keep chatting until the user quits
while True:
    # Wait for the user to type, and remove extra spaces from the ends
    question = input("You: ").strip()

    # Stop the program if the user types quit or exit
    if question.lower() in ("quit", "exit"):
        break

    # If nothing was typed, go back and ask again
    if not question:
        continue

    # Save what the user said to the memory
    messages.append({"role": "user", "content": question})

    # Send the whole chat to Gemma and wait for a reply
    # think=False makes it answer faster
    reply = ollama.chat(model=MODEL, messages=messages, think=False)

    # Take just the text out of the reply
    answer = reply.message.content

    # Save DUME's answer too, so it remembers what it said
    messages.append({"role": "assistant", "content": answer})

    # Show the answer without the mood tag, then say it out loud
    print("DUME:", re.sub(r"\[.*?\]\s*", "", answer))
    speak(answer)