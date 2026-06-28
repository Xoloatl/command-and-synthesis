# =========================================================================
#  SOL - Text To Speech (piper-tts)
#  Copy bmo.onnx and bmo.onnx.json into SOL2/voices/ to use BMO voice
# =========================================================================

import os
import re
import numpy as np
import sounddevice as sd

VOICE_MODEL = "voices/bmo.onnx"
SPEAKER_DEVICE = 4  # Realtek Speaker/HP

piper_voice = None

def init_tts():
    global piper_voice
    try:
        from piper.voice import PiperVoice
        if os.path.exists(VOICE_MODEL):
            print(f"[TTS] Loading voice from {VOICE_MODEL}...")
            piper_voice = PiperVoice.load(VOICE_MODEL)
            print("[TTS] Voice ready.")
        else:
            print(f"[TTS] Voice model not found at {VOICE_MODEL}.")
            print("[TTS] Copy bmo.onnx and bmo.onnx.json into SOL2/voices/")
            print("[TTS] Running in silent mode.")
    except Exception as e:
        print(f"[TTS] Error: {e}")

def speak(text: str):
    if piper_voice is None:
        return
    clean = re.sub(r"[^\w\s,.!?:-]", "", text).strip()
    if not clean:
        return
    try:
        chunks = list(piper_voice.synthesize(clean))
        if not chunks:
            return
        audio = np.concatenate([c.audio_float_array for c in chunks])
        sample_rate = chunks[0].sample_rate
        sd.play(audio, samplerate=sample_rate, device=SPEAKER_DEVICE)
        sd.wait()
    except Exception as e:
        print(f"[TTS] Playback error: {e}")