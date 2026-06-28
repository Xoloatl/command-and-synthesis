# =========================================================================
#  SOL - Router (Agentic Loop)
#  Replaces keyword matching with BMO-style JSON action detection.
#  Model decides: plain text OR JSON action. We detect and route.
# =========================================================================

import re
import json
import requests
from brain.prompts import MODULE_PROMPTS
from brain.tools import TOOL_MAP, run_tool
from brain.state import set_state
from memory.memory import (
    remember, get_recent_memory, get_patterns,
    get_long_term_memory, detect_patterns, process_long_term_memory
)

OLLAMA_URL = "http://localhost:11434/api/chat"

MODELS = {
    "heart":   "llama3.1:8b",
    "planner": "llama3.1:8b",
    "doer":    "llama3.1:8b",
}

OLLAMA_OPTIONS = {
    "temperature": 0.7,
    "top_k": 40,
    "top_p": 0.9,
    "num_thread": 4,
}

# =========================================================================
# INTENT CLASSIFICATION
# Uses a lightweight LLM call to classify intent instead of keywords
# =========================================================================

CLASSIFIER_PROMPT = """Classify this message into exactly one of: heart, planner, doer.

heart   = emotional support, feelings, mental health, personal struggles
planner = strategy, goals, habits, scheduling, decision making, planning
doer    = tasks, code, search, calculation, technical questions, factual lookup

Reply with ONLY one word: heart, planner, or doer.

Message: {message}"""

def classify_intent(message: str) -> str:
    try:
        r = requests.post(OLLAMA_URL, json={
            "model": MODELS["heart"],
            "messages": [
                {"role": "user", "content": CLASSIFIER_PROMPT.format(message=message)}
            ],
            "stream": False,
            "options": {"temperature": 0.1, "num_thread": 4}
        }, timeout=30)
        r.raise_for_status()
        intent = r.json().get("message", {}).get("content", "").strip().lower()
        if intent in ("heart", "planner", "doer"):
            print(f"[ROUTER] Intent: {intent}")
            return intent
    except Exception as e:
        print(f"[ROUTER] Classifier error: {e}")

    # Fallback: simple keyword check
    msg = message.lower()
    if any(w in msg for w in ["feel", "sad", "anxious", "stressed", "lonely", "worried"]):
        return "heart"
    if any(w in msg for w in ["plan", "goal", "strategy", "schedule", "habit"]):
        return "planner"
    return "doer"

# =========================================================================
# JSON ACTION DETECTION
# =========================================================================

def extract_json_action(text: str) -> dict | None:
    try:
        match = re.search(r'\{.*\}', text, re.DOTALL)
        if match:
            return json.loads(match.group(0))
        return None
    except:
        return None

# =========================================================================
# TOOL EXECUTION
# Maps BMO-style action names to SOL's existing TOOL_MAP
# =========================================================================

ACTION_ALIASES = {
    "search_web":       "web_search",
    "google":           "web_search",
    "lookup":           "web_search",
    "find":             "web_search",
    "get_info":         "web_search",
    "wikipedia_search": "wikipedia_search",
    "wiki":             "wikipedia_search",
    "who_is":           "wikipedia_search",
    "calculate":        "calculate",
    "compute":          "calculate",
    "get_time":         "get_time",
    "check_time":       "get_time",
    "save_note":        "save_note",
    "get_notes":        "get_notes",
}

def execute_action(action_data: dict) -> str:
    raw_action = action_data.get("action", "").lower().strip()
    tool_name = ACTION_ALIASES.get(raw_action)

    if not tool_name:
        print(f"[ROUTER] Unknown action: {raw_action}")
        return None

    # Build args from action_data
    args = {}
    if tool_name == "web_search":
        args["query"] = action_data.get("value") or action_data.get("query", "")
    elif tool_name == "wikipedia_search":
        args["topic"] = action_data.get("value") or action_data.get("topic", "")
    elif tool_name == "calculate":
        args["expression"] = action_data.get("value") or action_data.get("expression", "")
    elif tool_name == "save_note":
        args["title"] = action_data.get("title", "Note")
        args["content"] = action_data.get("content") or action_data.get("value", "")
    # get_time and get_notes take no args

    print(f"[TOOL] {raw_action} -> {tool_name}({args})")
    return run_tool(tool_name, args)

# =========================================================================
# CORE AGENTIC LOOP
# =========================================================================

def ask_module(intent: str, message: str) -> str:
    model = MODELS[intent]
    base_prompt = MODULE_PROMPTS[intent]

    # Inject memory into system prompt
    recent = get_recent_memory()[-3:]
    long_term = get_long_term_memory()[-5:]
    patterns = get_patterns()

    memory_text = "\n".join(
        f"User: {m.get('user','')}\nSOL: {m.get('sol','')}"
        for m in recent if isinstance(m, dict)
    )
    long_term_text = "\n".join(str(x) for x in long_term)
    pattern_text = ", ".join(f"{k}:{v}" for k, v in patterns.items())

    system_prompt = f"""{base_prompt}

--- MEMORY ---
Long term: {long_term_text}
Patterns: {pattern_text}
Recent:
{memory_text}
--- END MEMORY ---"""

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": message},
    ]

    set_state("thinking")

    try:
        # Round 1: get model response
        r = requests.post(OLLAMA_URL, json={
            "model": model,
            "messages": messages,
            "stream": False,
            "options": OLLAMA_OPTIONS,
        }, timeout=120)
        r.raise_for_status()
        content = r.json().get("message", {}).get("content", "").strip()

        print(f"[ROUTER] Raw response: {content[:100]}...")

        # Detect JSON action
        action_data = extract_json_action(content)

        if action_data and "action" in action_data:
            # Execute the tool
            tool_result = execute_action(action_data)

            if not tool_result:
                return "I'm not sure how to do that yet."

            # Round 2: summarize tool result naturally
            set_state("thinking")
            summary_messages = [
                {"role": "system", "content": f"{base_prompt}\nBe concise and natural."},
                {"role": "user", "content": message},
                {"role": "assistant", "content": content},
                {"role": "user", "content": f"Tool result: {tool_result}\nNow respond naturally to the user."}
            ]
            r2 = requests.post(OLLAMA_URL, json={
                "model": model,
                "messages": summary_messages,
                "stream": False,
                "options": OLLAMA_OPTIONS,
            }, timeout=120)
            r2.raise_for_status()
            return r2.json().get("message", {}).get("content", tool_result).strip()

        # Plain text response
        return content

    except requests.exceptions.Timeout:
        return "Sorry, that took too long. Try again."
    except Exception as e:
        print(f"[ROUTER] Error: {e}")
        return f"Something went wrong: {e}"

# =========================================================================
# MAIN ROUTE FUNCTION (called by API server)
# =========================================================================

def route(message: str) -> dict:
    # Update memory patterns
    detect_patterns(message)
    process_long_term_memory(message)

    # Classify intent
    intent = classify_intent(message)

    # Run agentic loop
    set_state("thinking")
    response = ask_module(intent, message)
    set_state("idle")

    # Save to memory
    remember(message, response)

    return {
        "intent": intent,
        "model": MODELS[intent],
        "response": response,
    }