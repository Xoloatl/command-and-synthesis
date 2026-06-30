# =========================================================================
#  CAS - Command and Synthesis
#  Single CMD window: ASCII face locked at top, chat scrolls below
#  Requires Cascadia Code font for box-drawing characters
# =========================================================================

import json
import os
import re
import datetime
import threading
import numpy as np
import sounddevice as sd
import ollama
from ddgs import DDGS
import math
import queue
import sys
import itertools
import time
import requests

tts_queue   = queue.Queue()
_print_lock = threading.Lock()

# =========================================================================
# CONFIGURATION
# =========================================================================

MIC_DEVICE        = 8
SPEAKER_DEVICE    = 4
SAMPLE_RATE       = 16000
CHANNELS          = 1
SILENCE_THRESHOLD = 0.015
SILENCE_DURATION  = 2.0
MAX_RECORD_TIME   = 30.0
VOICE_MODEL       = "voices/bmo.onnx"
TEXT_MODEL        = "llama3.1:8b"
SHORT_TERM_FILE   = "memory/chat_history.json"
LONG_TERM_FILE    = "memory/long_term.json"
PATTERNS_FILE     = "memory/patterns.json"
NOTES_FILE        = "memory/notes.json"

OLLAMA_OPTIONS = {
    'keep_alive': '-1',
    'num_thread': 6,
    'temperature': 0.7,
    'top_k': 40,
    'top_p': 0.9
}

FACE_TOP_ROW = 1
FACE_HEIGHT  = 11

# =========================================================================
# SYSTEM PROMPT
# =========================================================================

SYSTEM_PROMPT = """You are CAS - Command and Synthesis. A local AI assistant.
You operate in three modes depending on what the user needs:

HEART   - emotional support, stress reduction, empathy.
          Calm, warm, focused. Ask one question at a time.
PLANNER - strategy, goals, habits, decisions, scheduling, essay writing.
          For essays: ask about the assignment first (topic, length, thesis direction, tone).
          Produce structured outlines with specific scene-level details, not generic bullet points.
          Write in flowing prose, not lists.
DOER    - tasks, code, search, facts, calculation, execution.
          Direct, precise, minimal ambiguity.

You decide your mode based on what the user says. You don't announce the mode.
Keep responses concise - 2-4 sentences max unless the user asks for detail.
Do not add unsolicited suggestions or follow-up questions at the end of every message.

TOOL INSTRUCTIONS:
ALWAYS use the calculate tool for ANY arithmetic, math, or unit conversion.
NEVER do math in your head. NEVER show step-by-step manual calculations.
If the user asks a math question, output JSON immediately.
Output ONLY JSON when using a tool - never mix JSON with explanation text.
NEVER invent new actions. Only use the actions shown in the examples below.
If you cannot help with something, say so in plain text.

### EXAMPLES ###
User: What time is it?
You: {"action": "get_time"}

User: What's the weather like?
You: {"action": "get_weather"}

User: What's the weather in Atlanta?
You: {"action": "get_weather", "value": "Atlanta"}

User: Search for news about SpaceX.
You: {"action": "search_web", "value": "SpaceX news"}

User: Who invented the telephone?
You: {"action": "wikipedia_search", "value": "invention of the telephone"}

User: Calculate 15 percent of 340.
You: {"action": "calculate", "value": "340 * 0.15"}

User: Convert 12 feet to inches.
You: {"action": "calculate", "value": "12 ft to inch"}

User: Convert 25 mm to inches.
You: {"action": "calculate", "value": "25 mm to inch"}

User: Convert 100 kg to pounds.
You: {"action": "calculate", "value": "100 kg to pound"}

User: Convert 72 fahrenheit to celsius.
You: {"action": "calculate", "value": "72 degF to degC"}

User: A piece of wood is 16 by 12 inches with volume 532 cubic inches. Find the thickness.
You: {"action": "calculate", "value": "532 / (16 * 12)"}

User: What is 2 plus 2?
You: {"action": "calculate", "value": "2 + 2"}

User: What is the square root of 144?
You: {"action": "calculate", "value": "sqrt(144)"}

User: Save a note that I need to finish my resume.
You: {"action": "save_note", "title": "Resume", "content": "Need to finish resume"}

User: What are my notes?
You: {"action": "get_notes"}

User: Help me write an essay comparing two short stories.
You: What's the central argument you want to make? And do you have a length requirement or specific themes your professor wants you to address?

User: Write an outline for my essay on The Lottery and The Money.
You: Here's a working outline grounded in both texts:

Intro: Both Jackson and Diaz depict communities where tradition functions as coercion.

Body 1: The mechanics of belonging - Jackson's community cohesion depends on shared participation in violence. Diaz's narrator navigates between Dominican tradition and American life simultaneously.

Body 2: Agency vs victimhood - Tessie Hutchinson protests only when she loses, revealing prior complicity. Diaz's narrator acts - stealing, hiding, spending - choosing survival over purity.

Body 3: What tradition costs - Jackson's ending is visceral and irreversible. Diaz's is quieter but equally damaging.

Conclusion: Both stories argue communities exact a price for membership. The difference is whether the protagonist sees it coming.

User: I've been feeling really overwhelmed lately.
You: That sounds heavy. What's been weighing on you most?

User: Help me plan my week.
You: Let's start with your top three priorities. What absolutely needs to happen this week?

User: Write a Python function to reverse a string.
You: def reverse_string(s):
    return s[::-1]
### END EXAMPLES ###
"""

# =========================================================================
# ANSI
# =========================================================================

os.system("")

RESET   = "\033[0m"
BOLD    = "\033[1m"
DIM     = "\033[2m"
CYAN    = "\033[96m"
GREEN   = "\033[92m"
YELLOW  = "\033[93m"
ORANGE  = "\033[33m"
MAGENTA = "\033[95m"
RED     = "\033[91m"
WHITE   = "\033[97m"

def move_to(row, col=1):
    return f"\033[{row};{col}H"

def save_cursor():
    return "\033[s"

def restore_cursor():
    return "\033[u"

def clear_line():
    return "\033[2K"

# =========================================================================
# FACE DEFINITIONS - Cascadia Code box-drawing characters
# =========================================================================

W = 47

def pad(s):
    return s.ljust(W)

FACES = {
    "idle": {
        "color": CYAN,
        "frames": [[
            pad("  ╔═══════════════════════════════════════╗"),
            pad("  ║                                       ║"),
            pad("  ║      ◉                   ◉           ║"),
            pad("  ║                                       ║"),
            pad("  ║                                       ║"),
            pad("  ║          ╰───────────────╯            ║"),
            pad("  ║                                       ║"),
            pad("  ╠═══════════════════════════════════════╣"),
            pad("  ║          [ IDLE  ·  CAS ]             ║"),
            pad("  ╚═══════════════════════════════════════╝"),
            pad(""),
        ]],
    },
    "idle_blink": {
        "color": CYAN,
        "frames": [[
            pad("  ╔═══════════════════════════════════════╗"),
            pad("  ║                                       ║"),
            pad("  ║      ─                   ─            ║"),
            pad("  ║                                       ║"),
            pad("  ║                                       ║"),
            pad("  ║          ╰───────────────╯            ║"),
            pad("  ║                                       ║"),
            pad("  ╠═══════════════════════════════════════╣"),
            pad("  ║          [ IDLE  ·  CAS ]             ║"),
            pad("  ╚═══════════════════════════════════════╝"),
            pad(""),
        ]],
    },
    "listening": {
        "color": GREEN,
        "frames": [[
            pad("  ╔═══════════════════════════════════════╗"),
            pad("  ║                                       ║"),
            pad("  ║      ◎                   ◎           ║"),
            pad("  ║                                       ║"),
            pad("  ║                                       ║"),
            pad("  ║          ╰───────────────╯            ║"),
            pad("  ║          ─────────────────            ║"),
            pad("  ╠═══════════════════════════════════════╣"),
            pad("  ║       [ LISTENING  ·  CAS ]           ║"),
            pad("  ╚═══════════════════════════════════════╝"),
            pad(""),
        ]],
    },
    "thinking": {
        "color": YELLOW,
        "frames": [
            [
                pad("  ╔═══════════════════════════════════════╗"),
                pad("  ║                                       ║"),
                pad("  ║      ◔                   ◔           ║"),
                pad("  ║                                       ║"),
                pad("  ║          ─ ─ ─ ─ ─ ─ ─ ─            ║"),
                pad("  ║               .  .  .                 ║"),
                pad("  ║                                       ║"),
                pad("  ╠═══════════════════════════════════════╣"),
                pad("  ║       [ THINKING  ·  CAS ]            ║"),
                pad("  ╚═══════════════════════════════════════╝"),
                pad(""),
            ],
            [
                pad("  ╔═══════════════════════════════════════╗"),
                pad("  ║                                       ║"),
                pad("  ║      ─                   ─            ║"),
                pad("  ║                                       ║"),
                pad("  ║          ─ ─ ─ ─ ─ ─ ─ ─            ║"),
                pad("  ║                  .  .  .              ║"),
                pad("  ║                                       ║"),
                pad("  ╠═══════════════════════════════════════╣"),
                pad("  ║       [ THINKING  ·  CAS ]            ║"),
                pad("  ╚═══════════════════════════════════════╝"),
                pad(""),
            ],
        ],
    },
    "speaking": {
        "color": ORANGE,
        "frames": [
            [
                pad("  ╔═══════════════════════════════════════╗"),
                pad("  ║                                       ║"),
                pad("  ║      ◉                   ◉           ║"),
                pad("  ║                                       ║"),
                pad("  ║          ╭───────────────╮            ║"),
                pad("  ║          │               │            ║"),
                pad("  ║                                       ║"),
                pad("  ╠═══════════════════════════════════════╣"),
                pad("  ║       [ SPEAKING  ·  CAS ]            ║"),
                pad("  ╚═══════════════════════════════════════╝"),
                pad(""),
            ],
            [
                pad("  ╔═══════════════════════════════════════╗"),
                pad("  ║                                       ║"),
                pad("  ║      ◉                   ◉           ║"),
                pad("  ║                                       ║"),
                pad("  ║          ╭───────────────╮            ║"),
                pad("  ║          │  ~ ~ ~ ~ ~ ~  │            ║"),
                pad("  ║                                       ║"),
                pad("  ╠═══════════════════════════════════════╣"),
                pad("  ║       [ SPEAKING  ·  CAS ]            ║"),
                pad("  ╚═══════════════════════════════════════╝"),
                pad(""),
            ],
            [
                pad("  ╔═══════════════════════════════════════╗"),
                pad("  ║                                       ║"),
                pad("  ║      ◉                   ◉           ║"),
                pad("  ║                                       ║"),
                pad("  ║          ╭───────────────╮            ║"),
                pad("  ║          ╰───────────────╯            ║"),
                pad("  ║                                       ║"),
                pad("  ╠═══════════════════════════════════════╣"),
                pad("  ║       [ SPEAKING  ·  CAS ]            ║"),
                pad("  ╚═══════════════════════════════════════╝"),
                pad(""),
            ],
            [
                pad("  ╔═══════════════════════════════════════╗"),
                pad("  ║                                       ║"),
                pad("  ║      ◉                   ◉           ║"),
                pad("  ║                                       ║"),
                pad("  ║          ╭───────────────╮            ║"),
                pad("  ║          │  o  o  o  o   │            ║"),
                pad("  ║                                       ║"),
                pad("  ╠═══════════════════════════════════════╣"),
                pad("  ║       [ SPEAKING  ·  CAS ]            ║"),
                pad("  ╚═══════════════════════════════════════╝"),
                pad(""),
            ],
        ],
    },
    "warmup": {
        "color": MAGENTA,
        "frames": [[
            pad("  ╔═══════════════════════════════════════╗"),
            pad("  ║                                       ║"),
            pad("  ║      ○                   ○           ║"),
            pad("  ║                                       ║"),
            pad("  ║                                       ║"),
            pad("  ║          ─ ─ ─ ─ ─ ─ ─ ─            ║"),
            pad("  ║                                       ║"),
            pad("  ╠═══════════════════════════════════════╣"),
            pad("  ║        [ WARMUP  ·  CAS ]             ║"),
            pad("  ╚═══════════════════════════════════════╝"),
            pad(""),
        ]],
    },
    "error": {
        "color": RED,
        "frames": [[
            pad("  ╔═══════════════════════════════════════╗"),
            pad("  ║                                       ║"),
            pad("  ║      ✕                   ✕           ║"),
            pad("  ║                                       ║"),
            pad("  ║                                       ║"),
            pad("  ║          ╭~~~~~~~~~~~~~╮             ║"),
            pad("  ║                                       ║"),
            pad("  ╠═══════════════════════════════════════╣"),
            pad("  ║        [ ERROR  ·  CAS ]              ║"),
            pad("  ╚═══════════════════════════════════════╝"),
            pad(""),
        ]],
    },
}

# =========================================================================
# FACE ENGINE
# =========================================================================

_face_state   = "warmup"
_face_running = False
_face_thread  = None
_face_frame   = 0

def draw_face_at_top(lines, color):
    with _print_lock:
        out = save_cursor()
        for i, line in enumerate(lines):
            out += move_to(FACE_TOP_ROW + i, 1)
            out += clear_line()
            out += f"{color}{line}{RESET}"
        out += restore_cursor()
        sys.stdout.write(out)
        sys.stdout.flush()

def _face_loop():
    global _face_running, _face_frame
    idle_tick = 0
    while _face_running:
        state = _face_state
        if state == "idle":
            if idle_tick % 8 == 0 and idle_tick > 0:
                draw_face_at_top(FACES["idle_blink"]["frames"][0], CYAN)
                time.sleep(0.1)
                draw_face_at_top(FACES["idle"]["frames"][0], CYAN)
            else:
                draw_face_at_top(FACES["idle"]["frames"][0], CYAN)
            idle_tick += 1
            time.sleep(0.6)
        elif state in FACES:
            face   = FACES[state]
            frames = face["frames"]
            color  = face["color"]
            frame  = frames[_face_frame % len(frames)]
            _face_frame += 1
            draw_face_at_top(frame, color)
            speed = 0.15 if state == "speaking" else 0.45
            time.sleep(speed)
        else:
            time.sleep(0.5)

def set_face(state):
    global _face_state, _face_frame
    if state != _face_state:
        _face_frame = 0
    _face_state = state

def start_face():
    global _face_running, _face_thread
    _face_running = True
    _face_thread  = threading.Thread(target=_face_loop, daemon=True)
    _face_thread.start()

def stop_face():
    global _face_running
    _face_running = False

def reserve_face_space():
    for _ in range(FACE_HEIGHT + 1):
        sys.stdout.write("\n")
    sys.stdout.flush()

# =========================================================================
# CHAT OUTPUT
# =========================================================================

def chat_out(text):
    with _print_lock:
        sys.stdout.write(text)
        sys.stdout.flush()

def cas_print(text):
    chat_out(f"\n  {CYAN}CAS{RESET}: {text}\n")

def safe_print(text):
    chat_out(text)

# =========================================================================
# STARTUP LOGO
# =========================================================================

def startup_animation():
    logo = [
        f"  {CYAN}{BOLD}  ██████╗ █████╗ ███████╗{RESET}",
        f"  {CYAN}{BOLD} ██╔════╝██╔══██╗██╔════╝{RESET}",
        f"  {CYAN}{BOLD} ██║     ███████║███████╗{RESET}",
        f"  {CYAN}{BOLD} ██║     ██╔══██║╚════██║{RESET}",
        f"  {CYAN}{BOLD} ╚██████╗██║  ██║███████║{RESET}",
        f"  {CYAN}{BOLD}  ╚═════╝╚═╝  ╚═╝╚══════╝{RESET}",
        f"  {GREEN}{BOLD}    Command and Synthesis  {RESET}",
        f"  {DIM}  ══════════════════════════{RESET}",
    ]
    for line in logo:
        sys.stdout.write(line + "\n")
        time.sleep(0.05)
    sys.stdout.write("\n")
    sys.stdout.flush()

# =========================================================================
# PIPER TTS
# =========================================================================

piper_voice = None

def init_tts():
    global piper_voice
    try:
        from piper.voice import PiperVoice
        if os.path.exists(VOICE_MODEL):
            safe_print(f"[TTS] Loading voice...\n")
            piper_voice = PiperVoice.load(VOICE_MODEL)
            safe_print(f"[TTS] Voice ready.\n")
        else:
            safe_print(f"[TTS] Voice model not found. Silent mode.\n")
    except Exception as e:
        safe_print(f"[TTS] Error: {e}\n")

def speak(text):
    if piper_voice is None:
        return
    clean = re.sub(r"[^\w\s,.!?:-]", "", text).strip()
    if not clean:
        return
    try:
        chunks = list(piper_voice.synthesize(clean))
        if not chunks:
            return
        audio       = np.concatenate([c.audio_float_array for c in chunks])
        sample_rate = chunks[0].sample_rate
        sd.play(audio, samplerate=sample_rate, device=SPEAKER_DEVICE)
        sd.wait()
    except Exception as e:
        safe_print(f"[TTS] Playback error: {e}\n")

def tts_worker():
    while True:
        text = tts_queue.get()
        if text is None:
            break
        set_face("speaking")
        speak(text)
        if tts_queue.empty():
            set_face("idle")
        tts_queue.task_done()

def flush_tts_queue():
    while not tts_queue.empty():
        try:
            tts_queue.get_nowait()
            tts_queue.task_done()
        except:
            break

# =========================================================================
# WHISPER STT
# =========================================================================

whisper_model = None

def init_stt():
    global whisper_model
    try:
        from faster_whisper import WhisperModel
        safe_print("[STT] Loading Whisper tiny.en...\n")
        whisper_model = WhisperModel("tiny.en", device="cpu", compute_type="int8")
        safe_print("[STT] Whisper ready.\n")
    except Exception as e:
        safe_print(f"[STT] Error: {e}\n")

def record_voice():
    set_face("listening")
    safe_print(f"\n  {GREEN}[MIC]{RESET} Recording... speak now.\n")
    time.sleep(0.3)

    buffer          = []
    silent_chunks   = 0
    chunk_duration  = 0.05
    chunk_size      = int(SAMPLE_RATE * chunk_duration)
    num_silent      = int(SILENCE_DURATION / chunk_duration)
    max_chunks      = int(MAX_RECORD_TIME / chunk_duration)
    recorded_chunks = 0
    silence_started = False

    def callback(indata, frames, time_info, status):
        nonlocal silent_chunks, recorded_chunks, silence_started
        volume = np.linalg.norm(indata) / np.sqrt(len(indata))
        buffer.append(indata.copy())
        recorded_chunks += 1
        if recorded_chunks < 10:
            return
        if volume < SILENCE_THRESHOLD:
            silent_chunks += 1
            if silent_chunks >= num_silent:
                silence_started = True
        else:
            silent_chunks = 0

    try:
        with sd.InputStream(
            samplerate=SAMPLE_RATE, channels=CHANNELS, dtype='float32',
            device=MIC_DEVICE, blocksize=chunk_size, callback=callback
        ):
            while not silence_started and recorded_chunks < max_chunks:
                sd.sleep(int(chunk_duration * 1000))
    except Exception as e:
        safe_print(f"  [MIC] Error: {e}\n")
        set_face("error")
        return None

    set_face("thinking")
    if not buffer:
        return None
    audio = np.concatenate(buffer, axis=0).flatten()
    safe_print(f"  [MIC] Recorded {len(audio)/SAMPLE_RATE:.1f}s\n")
    return audio

def transcribe(audio):
    if whisper_model is None:
        return ""
    try:
        segments, _ = whisper_model.transcribe(
            audio, language="en", beam_size=1, vad_filter=True
        )
        return " ".join(s.text for s in segments).strip()
    except Exception as e:
        safe_print(f"  [STT] Error: {e}\n")
        return ""

# =========================================================================
# MEMORY
# =========================================================================

PATTERN_KEYWORDS = {
    "coding":      ["python", "code", "programming", "flask", "api", "debug", "script"],
    "engineering": ["cad", "mechanical", "electrical", "motor", "circuit", "design", "fabrication"],
    "ai":          ["ai", "llm", "ollama", "model", "neural", "agent", "machine learning"],
    "music":       ["guitar", "chord", "music", "song", "fl studio", "daw", "beat"],
    "school":      ["class", "homework", "exam", "college", "assignment", "grade", "professor"],
    "robotics":    ["robot", "servo", "raspberry pi", "esp32", "sensor", "actuator"],
}

IMPORTANT_TRIGGERS = [
    "my name is", "i am ", "i'm ", "i work", "i live", "i study",
    "my goal", "my project", "i want to build", "i'm building",
    "remember that", "don't forget", "important:", "my dream",
    "i'm learning", "i hate", "i love", "my favorite",
]

def load_json(path, default):
    os.makedirs("memory", exist_ok=True)
    if not os.path.exists(path):
        with open(path, "w") as f:
            json.dump(default, f)
    with open(path, "r") as f:
        return json.load(f)

def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)

def load_memory():
    os.makedirs("memory", exist_ok=True)
    if os.path.exists(SHORT_TERM_FILE):
        try:
            with open(SHORT_TERM_FILE, "r") as f:
                return json.load(f)
        except:
            pass
    return [{"role": "system", "content": SYSTEM_PROMPT}]

def save_memory(memory, session):
    full = memory + session
    conv = full[1:]
    if len(conv) > 20:
        conv = conv[-20:]
    with open(SHORT_TERM_FILE, "w") as f:
        json.dump([full[0]] + conv, f, indent=4)

def detect_patterns(text):
    patterns = load_json(PATTERNS_FILE, {})
    if not isinstance(patterns, dict):
        patterns = {}
    for category, keywords in PATTERN_KEYWORDS.items():
        for keyword in keywords:
            if keyword in text.lower():
                patterns[category] = patterns.get(category, 0) + 1
    save_json(PATTERNS_FILE, patterns)

def get_long_term():
    return load_json(LONG_TERM_FILE, [])

def store_long_term(fact):
    long_term = load_json(LONG_TERM_FILE, [])
    if fact not in long_term:
        long_term.append(fact)
        long_term = long_term[-100:]
        save_json(LONG_TERM_FILE, long_term)

def process_memory(message):
    if any(t in message.lower() for t in IMPORTANT_TRIGGERS):
        store_long_term(message[:200])

def load_user_context():
    if os.path.exists("config.json"):
        try:
            with open("config.json", "r") as f:
                data = json.load(f)
                return data.get("user_context", [])
        except:
            pass
    return []

def build_memory_context():
    long_term    = get_long_term()
    patterns     = load_json(PATTERNS_FILE, {})
    user_context = load_user_context()
    context      = ""

    if user_context:
        facts    = "\n".join(f"- {f}" for f in user_context)
        context += f"\n--- WHO YOU ARE TALKING TO ---\n{facts}\n"

    if long_term:
        facts    = "\n".join(f"- {f}" for f in long_term[-15:])
        context += f"\n--- LEARNED FACTS ---\n{facts}\n"

    if patterns:
        top     = sorted(patterns.items(), key=lambda x: x[1], reverse=True)[:5]
        topics  = ", ".join(f"{k}({v})" for k, v in top)
        context += f"\n--- USER INTERESTS ---\n{topics}\n"

    return context

# =========================================================================
# TOOLS
# =========================================================================

def tool_get_time():
    return datetime.datetime.now().strftime("Current time: %I:%M %p, %A %B %d, %Y")

def tool_get_weather(location=None):
    try:
        if not location:
            location = "Lawrenceville"
        loc_encoded = location.replace(" ", "+")
        url = f"https://wttr.in/{loc_encoded}?format=%C+%t+%h+%w"
        r = requests.get(url, timeout=8)
        if r.status_code == 200:
            return f"Weather in {location}: {r.text.strip()}"
        return f"Could not get weather for {location}."
    except Exception as e:
        return f"Weather error: {e}"

def tool_search_web(value):
    try:
        with DDGS() as ddgs:
            results = []
            try:
                results = list(ddgs.text(value, region='us-en', max_results=2))
            except:
                pass
            if not results:
                try:
                    results = list(ddgs.news(value, region='us-en', max_results=2))
                except:
                    pass
            if results:
                return "\n".join(
                    f"- {r.get('title','')}: {r.get('body', r.get('snippet',''))[:200]}"
                    for r in results
                )
            return f"No results found for '{value}'."
    except Exception as e:
        return f"Search error: {e}"

def tool_wikipedia_search(value):
    import requests
    try:
        url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{requests.utils.quote(value)}"
        r   = requests.get(url, timeout=8)
        if r.status_code == 200:
            return r.json().get("extract", "No summary.")[:800]
        return f"No Wikipedia article found for '{value}'"
    except Exception as e:
        return f"Wikipedia error: {e}"

UNIT_ALIASES = {
    "in":    "inch",    "ins":   "inch",    "inches": "inch",
    "ft":    "foot",    "feet":  "foot",
    "lbs":   "pound",   "lb":    "pound",
    "kg":    "kilogram","kgs":   "kilogram",
    "m":     "meter",   "km":    "kilometer",
    "mm":    "millimeter","cm":  "centimeter",
    "mph":   "mile/hour","kph":  "kilometer/hour",
    "psi":   "pound_force_per_square_inch",
    "mpa":   "megapascal","kpa": "kilopascal",
    "gal":   "gallon",  "l":     "liter",    "ml": "milliliter",
    "oz":    "ounce",
    "f":     "degF",    "c":     "degC",     "k":  "kelvin",
    "fahrenheit": "degF","celsius": "degC",
}

def tool_calculate(value):
    try:
        import sympy as sp
        from pint import UnitRegistry
        ureg = UnitRegistry()

        val_lower = value.lower().strip()

        # Normalize math notation
        value = value.replace("^", "**")
        value = value.replace("π", "pi")
        value = value.replace("×", "*")
        value = value.replace("÷", "/")

        # Unit conversion
        convert_match = re.search(
            r'([\d.]+)\s*([a-zA-Z_/]+)\s+(?:to|->)\s+([a-zA-Z_/]+)',
            val_lower
        )
        if convert_match:
            amount    = float(convert_match.group(1))
            raw_from  = convert_match.group(2).strip()
            raw_to    = convert_match.group(3).strip()
            from_unit = UNIT_ALIASES.get(raw_from, raw_from)
            to_unit   = UNIT_ALIASES.get(raw_to, raw_to)
            try:
                result = (amount * ureg(from_unit)).to(to_unit)
                return f"{amount} {raw_from} = {result:.6g}"
            except Exception:
                pass

        # Percentage shortcut
        pct_match = re.search(r'([\d.]+)\s*%\s*of\s*([\d.]+)', val_lower)
        if pct_match:
            pct   = float(pct_match.group(1))
            total = float(pct_match.group(2))
            return f"{pct}% of {total} = {pct * total / 100}"

        # Sympy symbolic math
        x, y, z, t = sp.symbols('x y z t')
        ld = {
            'x': x, 'y': y, 'z': z, 't': t,
            'pi': sp.pi, 'PI': sp.pi, 'e': sp.E,
            'sqrt': sp.sqrt, 'log': sp.log,
            'ln': lambda a: sp.log(a),
            'log10': lambda a: sp.log(a, 10),
            'sin': sp.sin, 'cos': sp.cos, 'tan': sp.tan,
            'asin': sp.asin, 'acos': sp.acos, 'atan': sp.atan,
            'exp': sp.exp, 'abs': sp.Abs,
            'diff': sp.diff, 'integrate': sp.integrate,
            'solve': sp.solve, 'simplify': sp.simplify,
            'expand': sp.expand, 'factor': sp.factor,
            'limit': sp.limit, 'Matrix': sp.Matrix,
        }
        for k in dir(math):
            if not k.startswith('_') and k not in ld:
                ld[k] = getattr(math, k)

        result = eval(value, {"__builtins__": {}}, ld)

        if hasattr(result, 'evalf'):
            n = result.evalf()
            if n != result:
                return f"{value} = {result} ~ {float(n):.6g}"
            return f"{value} = {result}"

        return f"{value} = {result}"

    except Exception as e:
        return f"Calculation error: {e}"

def tool_save_note(title, content):
    try:
        os.makedirs("memory", exist_ok=True)
        notes = []
        if os.path.exists(NOTES_FILE):
            with open(NOTES_FILE) as f:
                notes = json.load(f)
        notes.append({"title": title, "content": content,
                       "timestamp": datetime.datetime.now().isoformat()})
        with open(NOTES_FILE, "w") as f:
            json.dump(notes, f, indent=2)
        return f"Note saved: '{title}'"
    except Exception as e:
        return f"Error saving note: {e}"

def tool_get_notes():
    try:
        if not os.path.exists(NOTES_FILE):
            return "No notes saved yet."
        with open(NOTES_FILE) as f:
            notes = json.load(f)
        if not notes:
            return "No notes saved yet."
        return "\n".join(
            f"- {n['title']}: {n['content']} ({n['timestamp'][:10]})"
            for n in notes[-10:]
        )
    except Exception as e:
        return f"Error reading notes: {e}"

def execute_action(action_data):
    action  = action_data.get("action", "").lower().strip()
    value   = action_data.get("value", "")
    title   = action_data.get("title", "Note")
    content = action_data.get("content", value)

    ALIASES = {
    "search_web":       "search_web",
    "google":           "search_web",
    "lookup":           "search_web",
    "find":             "search_web",
    "get_info":         "search_web",
    "wikipedia_search": "wikipedia_search",
    "wiki":             "wikipedia_search",
    "calculate":        "calculate",
    "compute":          "calculate",
    "convert":          "calculate",
    "conversion":       "calculate",
    "unit_convert":     "calculate",
    "get_time":         "get_time",
    "check_time":       "get_time",
    "get_weather":      "get_weather",
    "weather":          "get_weather",
    "save_note":        "save_note",
    "get_notes":        "get_notes",
}

    resolved = ALIASES.get(action)
    safe_print(f"  [TOOL] {action} -> {resolved}\n")

    if resolved == "get_time":         return tool_get_time()
    if resolved == "search_web":       return tool_search_web(value)
    if resolved == "wikipedia_search": return tool_wikipedia_search(value)
    if resolved == "calculate":        return tool_calculate(value)
    if resolved == "save_note":        return tool_save_note(title, content)
    if resolved == "get_notes":        return tool_get_notes()
    if resolved == "get_weather":      return tool_get_weather(value)
    return None

def extract_json(text):
    try:
        match = re.search(r'\{[^{}]*"action"[^{}]*\}', text, re.DOTALL)
        if match:
            return json.loads(match.group(0))
        return None
    except:
        return None

# =========================================================================
# AGENTIC LOOP
# =========================================================================

def chat_and_respond(text, permanent_memory, session_memory):
    if "forget everything" in text.lower() or "reset memory" in text.lower():
        session_memory.clear()
        permanent_memory.clear()
        permanent_memory.append({"role": "system", "content": SYSTEM_PROMPT})
        save_memory(permanent_memory, session_memory)
        cas_print("Memory cleared.")
        tts_queue.put("Memory cleared.")
        return

    flush_tts_queue()

    if len(session_memory) > 20:
        session_memory[:] = session_memory[-20:]

    memory_context  = build_memory_context()
    enriched_system = SYSTEM_PROMPT + memory_context
    enriched_memory = [{"role": "system", "content": enriched_system}] + permanent_memory[1:]
    messages        = enriched_memory + session_memory + [{"role": "user", "content": text}]

    set_face("thinking")

    full_response   = ""
    sentence_buffer = ""
    is_action_mode  = False
    header_printed  = False

    stream = None
    for attempt in range(2):
        try:
            stream = ollama.chat(
                model=TEXT_MODEL,
                messages=messages,
                stream=True,
                options=OLLAMA_OPTIONS
            )
            break
        except Exception as e:
            if attempt == 0:
                time.sleep(1)
            else:
                safe_print(f"\n  [ERROR] {e}\n")
                set_face("error")
                return

    try:
        for chunk in stream:
            content        = chunk['message']['content']
            full_response += content

            if not is_action_mode and '{"' in full_response and '"action"' in full_response:
                is_action_mode = True

            if is_action_mode:
                continue

            if not header_printed:
                chat_out(f"\n  {CYAN}CAS{RESET}: ")
                header_printed = True

            with _print_lock:
                sys.stdout.write(content)
                sys.stdout.flush()

            sentence_buffer += content
            if any(p in content for p in ".!?\n"):
                clean = sentence_buffer.strip()
                if clean and re.search(r'[a-zA-Z0-9]', clean):
                    tts_queue.put(clean)
                sentence_buffer = ""

        chat_out("\n")

        if not is_action_mode and sentence_buffer.strip():
            tts_queue.put(sentence_buffer.strip())

        if is_action_mode:
            action_data = extract_json(full_response)
            if not action_data:
                cas_print("I got confused trying to do that.")
                tts_queue.put("I got confused trying to do that.")
                session_memory.append({"role": "assistant", "content": "I got confused."})
                set_face("idle")
                return

            tool_result = execute_action(action_data)
            if not tool_result:
                cas_print("I'm not sure how to do that yet.")
                tts_queue.put("I'm not sure how to do that yet.")
                session_memory.append({"role": "assistant", "content": "Unknown action."})
                set_face("idle")
                return

            set_face("thinking")
            summary_messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user",   "content": text},
                {"role": "user",   "content": f"Tool result: {tool_result}\nRespond naturally and concisely."}
            ]
            final    = ollama.chat(
                model=TEXT_MODEL,
                messages=summary_messages,
                stream=False,
                options=OLLAMA_OPTIONS
            )
            response = final['message']['content'].strip()
            cas_print(response)
            tts_queue.put(response)
            session_memory.append({"role": "assistant", "content": response})

        else:
            session_memory.append({"role": "assistant", "content": full_response})

    except Exception as e:
        safe_print(f"\n  [ERROR] {e}\n")
        set_face("error")

    threading.Thread(target=process_memory, args=(text,), daemon=True).start()
    threading.Thread(target=detect_patterns, args=(text,), daemon=True).start()
    set_face("idle")

# =========================================================================
# AGENT LOOP
# =========================================================================

def agent_loop(permanent_memory, session_memory):
    safe_print(f"[INIT] Warming up {TEXT_MODEL}...\n")
    try:
        ollama.generate(model=TEXT_MODEL, prompt="", keep_alive=-1)
        safe_print("[INIT] Model ready.\n")
    except Exception as e:
        safe_print(f"[INIT] Warning: {e}\n")

    set_face("idle")
    safe_print(f"\n  {CYAN}CAS{RESET} is ready.\n\n")
    tts_queue.put("Command and Synthesis online.")

    text_mode = False

    while True:
        try:
            if text_mode:
                safe_print(f"\n  {WHITE}You{RESET}: ")
                user_input = input().strip()
                if user_input.lower() == "voice":
                    text_mode = False
                    safe_print("  [MODE] Voice mode. Press ENTER to record.\n")
                    continue
            else:
                safe_print(f"\n  {DIM}Press ENTER to speak (or type 'text'/'quit'){RESET}: ")
                user_input = input().strip()
                if user_input.lower() == "text":
                    text_mode = True
                    safe_print("  [MODE] Text mode. Type 'voice' to switch back.\n")
                    continue
                if user_input.lower() in ("quit", "exit", "bye"):
                    break
                audio = record_voice()
                if audio is None or len(audio) == 0:
                    safe_print(f"  {YELLOW}[CAS]{RESET} Didn't catch that.\n")
                    set_face("idle")
                    continue
                safe_print("  [STT] Transcribing...\n")
                user_input = transcribe(audio)
                if not user_input:
                    safe_print(f"  {YELLOW}[CAS]{RESET} Didn't catch that.\n")
                    set_face("idle")
                    continue
                safe_print(f"\n  {WHITE}You{RESET}: {user_input}\n")

        except (EOFError, KeyboardInterrupt):
            break

        if not user_input:
            continue
        if user_input.lower() in ("quit", "exit", "bye"):
            break

        chat_and_respond(user_input, permanent_memory, session_memory)

    safe_print("\n  [CAS] Shutting down.\n")
    tts_queue.put("Goodbye.")
    time.sleep(2)
    save_memory(permanent_memory, session_memory)
    stop_face()

# =========================================================================
# MAIN
# =========================================================================

def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))

    sys.stdout.write("\033[2J\033[H")
    sys.stdout.flush()

    startup_animation()

    sys.stdout.write("  Press ENTER to record voice.\n")
    sys.stdout.write("  Type 'text' to switch to text mode.\n")
    sys.stdout.write("  Type 'quit' to exit.\n\n")
    sys.stdout.flush()

    init_tts()
    init_stt()

    permanent_memory = load_memory()
    session_memory   = []

    threading.Thread(target=tts_worker, daemon=True).start()

    reserve_face_space()
    start_face()
    time.sleep(0.8)

    threading.Thread(
        target=agent_loop,
        args=(permanent_memory, session_memory),
        daemon=True
    ).start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        stop_face()
        sys.exit(0)

if __name__ == "__main__":
    main()