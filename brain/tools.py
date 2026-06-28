# =========================================================================
#  SOL - Tools
#  All 6 tools from original SOL + fixed DuckDuckGo import
# =========================================================================

import math
import json
import datetime
import os
import requests

# =========================================================================
# WEB SEARCH
# =========================================================================

def web_search(query: str) -> str:
    try:
        from ddgs import DDGS
        with DDGS() as ddgs:
            results = []
            try:
                results = list(ddgs.text(query, region='us-en', max_results=2))
            except Exception:
                pass
            if not results:
                try:
                    results = list(ddgs.news(query, region='us-en', max_results=2))
                except Exception:
                    pass
            if results:
                output = []
                for r in results:
                    title = r.get('title', '')
                    body = r.get('body', r.get('snippet', ''))
                    output.append(f"• {title}: {body[:200]}")
                return "\n".join(output)
            return f"No results found for '{query}'."
    except Exception as e:
        return f"Search error: {e}"

# =========================================================================
# CALCULATE
# =========================================================================

def calculate(expression: str) -> str:
    try:
        allowed = {k: getattr(math, k) for k in dir(math) if not k.startswith("_")}
        allowed["abs"] = abs
        allowed["round"] = round
        result = eval(expression, {"__builtins__": {}}, allowed)
        return f"{expression} = {result}"
    except Exception as e:
        return f"Calculation error: {e}"

# =========================================================================
# GET TIME
# =========================================================================

def get_time() -> str:
    now = datetime.datetime.now()
    return now.strftime("Current time: %I:%M %p, %A %B %d, %Y")

# =========================================================================
# WIKIPEDIA
# =========================================================================

def wikipedia_search(topic: str) -> str:
    try:
        url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{requests.utils.quote(topic)}"
        r = requests.get(url, timeout=8)
        if r.status_code == 200:
            return r.json().get("extract", "No summary available.")[:800]
        return f"No Wikipedia article found for '{topic}'"
    except Exception as e:
        return f"Wikipedia error: {e}"

# =========================================================================
# NOTES
# =========================================================================

NOTES_FILE = "memory/notes.json"

def save_note(title: str, content: str) -> str:
    try:
        notes = []
        if os.path.exists(NOTES_FILE):
            with open(NOTES_FILE) as f:
                notes = json.load(f)
        notes.append({
            "title": title,
            "content": content,
            "timestamp": datetime.datetime.now().isoformat()
        })
        with open(NOTES_FILE, "w") as f:
            json.dump(notes, f, indent=2)
        return f"Note saved: '{title}'"
    except Exception as e:
        return f"Error saving note: {e}"

def get_notes() -> str:
    try:
        if not os.path.exists(NOTES_FILE):
            return "No notes saved yet."
        with open(NOTES_FILE) as f:
            notes = json.load(f)
        if not notes:
            return "No notes saved yet."
        return "\n\n".join(
            f"📌 {n['title']}\n{n['content']}\n({n['timestamp'][:10]})"
            for n in notes[-10:]
        )
    except Exception as e:
        return f"Error reading notes: {e}"

# =========================================================================
# DISPATCHER
# =========================================================================

TOOL_MAP = {
    "web_search":       web_search,
    "calculate":        calculate,
    "get_time":         get_time,
    "wikipedia_search": wikipedia_search,
    "save_note":        save_note,
    "get_notes":        get_notes,
}

def run_tool(name: str, arguments: dict) -> str:
    fn = TOOL_MAP.get(name)
    if fn:
        try:
            return fn(**arguments)
        except Exception as e:
            return f"Tool error ({name}): {e}"
    return f"Unknown tool: {name}"