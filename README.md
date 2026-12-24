# Window Productivity Agent (WPA)

**Author: Beldhari Swapna**

An offline-first AI agent for Windows that you talk to. Say **"Hey Jarvis"**,
give a command, and WPA does it on your laptop — no internet needed for
voice, thinking, or most tasks. Everything runs locally: wake-word detection,
speech-to-text (Whisper), the LLM (Ollama), and text-to-speech.

## Features

### Voice assistant
- Wake word: **"Hey Jarvis"** (openWakeWord, runs offline)
- Speech-to-text with Faster Whisper, replies spoken back with TTS
- Continuous conversation mode with silence detection
- System tray icon to pause/exit, double-click desktop launcher
  (`wpa_launcher.pyw` + `wpa_icon.ico`) that starts everything offline

### Advanced capabilities
| Feature | What it does |
|---|---|
| 📄 Word editing | Edit `.docx` files with automatic timestamped backups; live-edit an open Word document (left unsaved for review) |
| 🖥️ App UI operation | Operate any application interface via UI Automation — list controls, click by visible label, type text, press keys (no blind coordinate clicking) |
| 💼 Job applications | Fill online job forms from a local `profile.json`, including resume upload and multi-step forms. **Fill-only by default** — never submits without your explicit confirmation |
| 🐞 Code debugging | Run your tests, send failures to the local LLM, apply fixes, re-run (up to 3 attempts); restores originals if still failing |
| 🤖 Multi-agent collaboration | A supervisor splits compound goals across document / desktop / job / coder specialists with a shared blackboard |

### Everyday tools
Open/close apps, file operations, websites, system tools, screenshots,
SQLite + ChromaDB memory, and a text mode for typing commands instead of
speaking.

## How it works

```
"Hey Jarvis" → Whisper (speech→text) → Intent classifier (local LLM)
            → Tool router → Tools / feature modules → Spoken reply
```

- **LLM:** Ollama locally (`qwen2.5:1.5b` works well on modest laptops)
- **Agent framework:** LangChain + LangGraph
- **Voice:** openWakeWord + Faster Whisper + Silero VAD + pyttsx3
- **Automation:** pywinauto (UI), Playwright (web forms), python-docx + COM (Word)

## Setup (Windows)

1. Install [Python 3.11+](https://www.python.org/downloads/) and
   [Ollama](https://ollama.com/download), then pull the model:
   ```
   ollama pull qwen2.5:1.5b
   ```
2. Clone and install:
   ```
   git clone https://github.com/BeldhariSwapna/Window_productivity_agent.git
   cd Window_productivity_agent
   setup_windows.bat
   ```
3. Copy `.env.example` to `.env` and adjust if needed.
4. For job applications, copy `profile.example.json` to `profile.json`
   and fill in your details (it is git-ignored, never uploaded).

## Run

Voice mode (say "Hey Jarvis"):
```
.venv\Scripts\python.exe -m src.wpa.main
```

Text mode (type commands):
```
.venv\Scripts\python.exe -m src.wpa.main --text
```

Or double-click the **WPA Agent** desktop icon created from
`wpa_launcher.pyw` — it starts Ollama if needed and forces offline mode.

## Example commands

- `what time is it`
- `open notepad`
- `list the controls in the Notepad window`
- `append "Hello" to C:\Users\you\notes.docx`
- `apply for the job at <url> and fill the form only`
- `debug the code in C:\Users\you\my_project`
- `plan a multi-agent task to edit my Word document and then fix the failing code`

## Project structure

```
src/wpa/
├── main.py            # entry point (voice + text mode)
├── agent/             # intent classifier, tool router, executor
│   └── tools/         # app/file/system/web tools + advanced_tools
├── features/          # word_editor, ui_operator, job_applications,
│                      # code_debugger, multi_agent
├── voice/             # wake word, speech-to-text, text-to-speech
├── memory/            # SQLite + ChromaDB memory
└── ui/                # system tray
docs/ADVANCED_FEATURES.md
tests/test_advanced_features.py
wpa_launcher.pyw       # offline double-click launcher
```

## Tests

```
python -m unittest tests.test_advanced_features -v
```

## Privacy

WPA runs locally. Your `profile.json`, resume, and `.env` stay on your
machine (git-ignored). Job applications are fill-only until you review
and submit yourself.

---

Built by **Beldhari Swapna** — Research & Development Engineer,
CS'27, IIIT RGUKT RK Valley.
GitHub: [@BeldhariSwapna](https://github.com/BeldhariSwapna)
