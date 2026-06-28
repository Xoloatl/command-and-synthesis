# CAS — Command and Synthesis

A fully local AI assistant that runs entirely on your machine. No cloud, no subscriptions, no data sent anywhere.

CAS runs in a single terminal window with an ASCII face that animates based on what it's doing — listening, thinking, speaking, or idle. It talks back using a custom voice model and understands you through a local speech recognition engine.

---

## What it does

- **Talks and listens** — voice in, voice out, fully offline
- **Three modes** — Heart (emotional support), Planner (strategy), Doer (tasks/code/search) — selected automatically based on what you say
- **Tool calling** — asks questions, decides whether to use a tool, executes it, summarizes the result naturally
- **Memory** — remembers facts about you across sessions, tracks topic patterns, saves notes
- **ASCII face** — animates directly in the terminal, changes expression per state

---

## Tools

| Tool | What it does |
|---|---|
| `get_time` | Current date and time |
| `search_web` | DuckDuckGo web search |
| `wikipedia_search` | Wikipedia article summaries |
| `calculate` | Math, symbolic algebra, unit conversions via SymPy |
| `save_note` | Save a note to memory |
| `get_notes` | Retrieve saved notes |

---

## Tech stack

| Layer | Library |
|---|---|
| LLM | [Ollama](https://ollama.com) + `llama3.1:8b` |
| Speech to text | [faster-whisper](https://github.com/SYSTRAN/faster-whisper) `tiny.en` |
| Text to speech | [piper-tts](https://github.com/rhasspy/piper) |
| Audio I/O | sounddevice |
| Math engine | SymPy |
| Web search | ddgs |

Everything runs locally on CPU. No GPU required.

---

## Requirements

- Windows 10/11
- Python 3.11
- [Ollama](https://ollama.com) installed and running
- `llama3.1:8b` pulled via Ollama

---

## Setup

**1. Clone the repo:**
```bash
git clone https://github.com/Xoloatl/command-and-synthesis.git
cd command-and-synthesis
```

**2. Create a virtual environment:**
```powershell
python -m venv venv
.\venv\Scripts\activate
```

**3. Install dependencies:**
```powershell
pip install -r requirements.txt
```

**4. Pull the LLM:**
```powershell
ollama pull llama3.1:8b
```

**5. Add a voice model:**

Download `bmo.onnx` and `bmo.onnx.json` from the [be-more-agent releases page](https://github.com/brenpoly/be-more-agent/releases/latest) and place them in a `voices/` folder:
```
command-and-synthesis/
└── voices/
    ├── bmo.onnx
    └── bmo.onnx.json
```

**6. Run:**
```powershell
python sol.py
```

Or double-click `cas.bat` if you set up the shortcut.

---

## Usage

| Input | Action |
|---|---|
| Press `ENTER` | Start recording voice |
| Speak, then pause | CAS transcribes and responds |
| Type `text` + ENTER | Switch to text input mode |
| Type `voice` + ENTER | Switch back to voice mode |
| Type `quit` + ENTER | Exit and save memory |
| Say `forget everything` | Clear all memory |

---

## Project structure

```
command-and-synthesis/
├── sol.py              # Main entry point
├── cas.bat             # Windows shortcut launcher
├── requirements.txt
└── faces/              # Optional: PNG sequences for tkinter face window
    ├── idle/
    ├── listening/
    ├── thinking/
    ├── speaking/
    ├── warmup/
    └── error/
```

Memory files are created automatically at runtime in a `memory/` folder (gitignored).

---

## Customization

**Change the LLM model** — edit `TEXT_MODEL` in `sol.py`:
```python
TEXT_MODEL = "llama3.2:3b"  # faster, less capable
TEXT_MODEL = "llama3.1:8b"  # default
```

**Change the voice** — swap the `.onnx` file in `voices/` and update `VOICE_MODEL` in `sol.py`. Any Piper-compatible voice model works.

**Change mic/speaker device** — edit `MIC_DEVICE` and `SPEAKER_DEVICE` in `sol.py`. Run this to list your devices:
```python
import sounddevice as sd
print(sd.query_devices())
```

**Add memory topics** — add keywords to `PATTERN_KEYWORDS` in `sol.py` to track new interest categories.

---

## Credits

- Voice model and agentic loop architecture inspired by [be-more-agent](https://github.com/brenpoly/be-more-agent) by brenpoly (MIT License)
- Built with [Ollama](https://ollama.com), [faster-whisper](https://github.com/SYSTRAN/faster-whisper), and [piper-tts](https://github.com/rhasspy/piper)

---

## License

MIT