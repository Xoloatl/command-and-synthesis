# =========================================================================
#  SOL - Speech To Text (faster-whisper)
# =========================================================================

import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16000
CHANNELS = 1
SILENCE_THRESHOLD = 0.01
SILENCE_DURATION = 1.5
MAX_RECORD_TIME = 30.0
MIC_DEVICE = 8  # Realtek Microphone Array

whisper_model = None

def init_stt():
    global whisper_model
    try:
        from faster_whisper import WhisperModel
        print("[STT] Loading Whisper tiny.en...")
        whisper_model = WhisperModel("tiny.en", device="cpu", compute_type="int8")
        print("[STT] Whisper ready.")
    except Exception as e:
        print(f"[STT] Error: {e}")

def record_voice() -> np.ndarray | None:
    print("[MIC] Recording... speak now.")
    buffer = []
    silent_chunks = 0
    chunk_duration = 0.05
    chunk_size = int(SAMPLE_RATE * chunk_duration)
    num_silent_chunks = int(SILENCE_DURATION / chunk_duration)
    max_chunks = int(MAX_RECORD_TIME / chunk_duration)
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
            if silent_chunks >= num_silent_chunks:
                silence_started = True
        else:
            silent_chunks = 0

    try:
        with sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype='float32',
            device=MIC_DEVICE,
            blocksize=chunk_size,
            callback=callback
        ):
            while not silence_started and recorded_chunks < max_chunks:
                sd.sleep(int(chunk_duration * 1000))
    except Exception as e:
        print(f"[MIC] Error: {e}")
        return None

    if not buffer:
        return None

    audio = np.concatenate(buffer, axis=0).flatten()
    print(f"[MIC] Recorded {len(audio)/SAMPLE_RATE:.1f}s")
    return audio

def transcribe(audio: np.ndarray) -> str:
    if whisper_model is None:
        return ""
    try:
        segments, _ = whisper_model.transcribe(
            audio,
            language="en",
            beam_size=1,
            vad_filter=True
        )
        return " ".join(s.text for s in segments).strip()
    except Exception as e:
        print(f"[STT] Transcription error: {e}")
        return ""