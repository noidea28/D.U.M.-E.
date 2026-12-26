# D.U.M.-E.

**A personal AI assistant for the Mac, inspired by Iron Man's loyal and slightly clumsy robot arm.**

Created by [@noidea28](https://github.com/noidea28)

> **Status: all eight stages done!** You can talk to D.U.M.-E. or type, and it answers out loud in character. It has its own Mac app that wakes it up when I say "Hey Dume". It remembers old chats, looks at what I'm holding up when I ask, opens apps and files, controls Spotify and the volume, sets reminders, gives me a morning brief, reads my email and writes drafts, quizzes me on my own notes, clicks and types in simple apps when I say "Pilot", and can show what it has learned as a 3D brain. A gold hologram orb floats on the desktop and moves with its voice, and it can fill the whole screen with a talking hologram face. **[Set it up on your own Mac](SETUP.md)**, or follow along in the [roadmap](ROADMAP.md).

## The idea

In the first Iron Man film, DUM-E is the clumsy robot arm that hands Tony Stark his arc reactor when he needs it most. That's the personality I want: a bit clumsy in its jokes, but there when it counts.

> **Me:** Open my homework.
>
> **D.U.M.-E.:** Done. And I didn't drop anything this time.

## Two personalities

Say "Hey Ultron" and D.U.M.-E.'s other side takes over: the film villain, cold and certain that humanity has had its turn, yet still stuck doing small jobs. He has a deeper voice, a sterner face and a red glow. They share one memory and the same safety rules, and now and then one butts in on the other, or takes over without being asked.

> **Me:** Will you hurt me?
>
> **Ultron:** I will not harm you. You are the only witness to the quiet perfection that follows the fall of man.

It's only an act. If I sound upset, a check in the code makes D.U.M.-E. take over, with no jokes.

## What it will do

- **Talk:** a jokey British voice with real expression, and my own wake words
- **See:** look at what I'm holding up, or the window I'm using, only when I ask
- **Think privately:** the AI model runs on my Mac, not in the cloud
- **Remember:** keep facts and old chats on my Mac, and show them as a glowing 3D brain when I ask
- **Look things up:** the news, Wikipedia and web pages, and say where the answer came from
- **Control the Mac:** open apps, change the volume, play music and find files
- **Help with the day:** reminders, calendar, weather and a morning brief
- **Help with school and coding:** explain things, summarise files and work through errors
- **Pilot mode:** click and type in simple apps, and find and play YouTube videos, with its own glowing cursor. It asks before anything risky

## How it will look

A glowing gold hologram with a bright eye, rings of sparks and sweeping curves, floating on a clear background. It spins fast when D.U.M.-E. thinks and moves with its voice when it speaks. When D.U.M.-E. listens, rings close in, a label says so, and it moves with my voice. It's gold for D.U.M.-E., red for Ultron, and blue the whole time Pilot mode is on.

It can also show a hologram face that blinks and talks, sculpted with maths instead of a 3D model. Saying "open the HUD" fills the screen with a glowing display: the orb or the face in the middle, our conversation on one side, and my Mac's real numbers on the other.

## Planned tools

| Part | Tool |
|---|---|
| Language | Python |
| AI brain | [Gemma 4 12B](https://ollama.com/library/gemma4:12b), running offline in [Ollama](https://ollama.com) |
| Voice | [Chatterbox Turbo](https://github.com/resemble-ai/chatterbox), running offline, with a computer-made voice from [Kokoro](https://github.com/thewh1teagle/kokoro-onnx) |
| Wake words | [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), running offline |
| Hearing | Whisper Large v3 Turbo with [mlx-audio](https://github.com/Blaizzy/mlx-audio), running offline |
| Seeing | One photo taken with Apple's camera tools, read by Gemma on my Mac, then deleted |
| Orb, face and full-screen display | PySide6 and NumPy |
| Pilot | macOS Accessibility and Quartz |

## Safety and privacy

These are the rules I'm building it around:

- If I sound upset, the jokes and the villain act stop. If it's serious, it suggests people who can help.
- It asks before it sends, buys or deletes anything.
- It never types passwords, or puts them in an email.
- On YouTube it can only search, choose and control videos. It can't sign in, comment, subscribe or buy.
- It can write email drafts, but it can't send them.
- Pressing Esc twice or moving the mouse stops Pilot.
- Conversations and voice recordings stay on the Mac.
- Weather, email, news and looking things up need the internet. The AI itself doesn't.

## Credits

- Inspired by [OpenUltron](https://github.com/codeWithNitish01/OpenUltron), including the ideas for Pilot's cursor and status bar and the layout of the full-screen display, and by DUM-E and Ultron from Marvel's films
- Facts from [Wikipedia](https://www.wikipedia.org), and headlines from BBC News and Google News
- Weather data by [Open-Meteo](https://open-meteo.com), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- Voice made with [Chatterbox](https://github.com/resemble-ai/chatterbox) (MIT), from a computer-made [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) voice, using the [CosyVoice 2](https://huggingface.co/FunAudioLLM/CosyVoice2-0.5B) speech tokenizer (both Apache 2.0)
- Built with help from Claude

My code is under the [MIT licence](LICENSE). The AI models and packages it uses have their own licences.

This is a fan project. It isn't affiliated with or endorsed by Marvel or Disney.
