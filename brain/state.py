# =========================================================================
#  SOL - State Tracker
#  Tracks current SOL state so the UI can reflect it
# =========================================================================

_current_state = "idle"

VALID_STATES = {"idle", "listening", "thinking", "speaking", "error"}

def set_state(state: str):
    global _current_state
    if state in VALID_STATES:
        _current_state = state
        print(f"[STATE] {state.upper()}")

def get_state() -> str:
    return _current_state