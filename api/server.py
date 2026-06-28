# =========================================================================
#  SOL - Flask API Server
#  Endpoints: /chat, /voice, /state
# =========================================================================

import threading
from flask import Flask, request, jsonify, send_from_directory
from brain.router import route
from brain.state import get_state, set_state
from voice.stt import init_stt, record_voice, transcribe
from voice.tts import init_tts, speak

app = Flask(__name__, static_folder="../UI")

# =========================================================================
# STARTUP
# =========================================================================

def startup():
    print("[SOL] Initializing voice systems...")
    init_tts()
    init_stt()
    print("[SOL] Ready.")

threading.Thread(target=startup, daemon=True).start()

# =========================================================================
# ROUTES
# =========================================================================

@app.route("/")
def index():
    return send_from_directory("../UI", "index.html")

@app.route("/chat", methods=["POST"])
def chat():
    data = request.get_json()
    message = data.get("message", "").strip()
    if not message:
        return jsonify({"error": "No message provided"}), 400

    use_voice = data.get("voice", False)

    set_state("thinking")
    result = route(message)
    set_state("idle")

    if use_voice:
        threading.Thread(
            target=speak,
            args=(result["response"],),
            daemon=True
        ).start()

    return jsonify(result)

@app.route("/voice", methods=["POST"])
def voice_input():
    """Record voice, transcribe, then route through SOL."""
    set_state("listening")
    audio = record_voice()

    if audio is None:
        set_state("idle")
        return jsonify({"error": "No audio captured"}), 400

    set_state("thinking")
    text = transcribe(audio)

    if not text:
        set_state("idle")
        return jsonify({"error": "Could not transcribe audio"}), 400

    result = route(text)
    result["transcription"] = text
    set_state("idle")

    threading.Thread(
        target=speak,
        args=(result["response"],),
        daemon=True
    ).start()

    return jsonify(result)

@app.route("/state", methods=["GET"])
def state():
    """Returns SOL's current state for UI polling."""
    return jsonify({"state": get_state()})