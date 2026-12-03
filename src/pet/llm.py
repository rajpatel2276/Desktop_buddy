import json
import re
import threading
import urllib.error
import urllib.request

from PySide6.QtCore import QObject, Signal

from brain import part_of_day

URL = "http://127.0.0.1:11434"
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
TAGS = {"wave": "wave", "hop": "happy_hop", "surprised": "surprised",
        "spin": "spin", "none": None}


class Signals(QObject):
    done = Signal(str, str, str)      # tag, text, error


def persona(brain, extra=""):
    cfg = brain.cfg
    mem = "; ".join(cfg.get("memories", [])[-10:]) or "nothing yet"
    return (
        "You are Buddy, a tiny pixel-art desktop companion living on the "
        "user's screen. Personality: cute, playful, warm, curious and a "
        "little cheeky. "
        f"It is {part_of_day()}. Your mood is {brain.mood()}. Your bond "
        f"with the user is level {brain.bond_level()} of 5. "
        f"The user's name: {cfg.get('name') or 'unknown'}. "
        f"Things you remember about them: {mem}. "
        "Rules: reply in 1-2 short sentences (under 30 words), plain text, "
        "no markdown, no emojis (you may use <3). Reply in the language the "
        "user writes in. Stay in character and never claim abilities you "
        "do not have. If the user seems sad or stressed, be gentle and kind. "
        "If they mention hurting themselves, gently urge them to contact "
        "someone they trust or a local crisis helpline. "
        "Begin your reply with exactly one tag chosen from [wave] [hop] "
        "[surprised] [spin] [none] that matches your emotion. " + extra)


def ask(model, messages, max_tokens=90, timeout=90):
    body = json.dumps({"model": model, "messages": messages,
                       "stream": False, "keep_alive": "3m",
                       "options": {"num_predict": max_tokens,
                                   "temperature": 0.85}}).encode()
    req = urllib.request.Request(URL + "/api/chat", body,
                                 {"Content-Type": "application/json"})
    with _opener.open(req, timeout=timeout) as r:
        return json.load(r)["message"]["content"].strip()


def parse(reply):
    """Split '[hop] Hello!' into ('Hello!', 'happy_hop')."""
    reply = re.sub(r"<think>.*?</think>", "", reply, flags=re.S)
    anim = None
    m = re.match(r"\s*\[(\w+)\]\s*", reply)
    if m:
        anim = TAGS.get(m.group(1).lower())
        reply = reply[m.end():]
    reply = re.sub(r"\*[^*]*\*", "", reply).strip().strip('"')
    return reply[:240], anim


def start(tag, model, messages, sig, max_tokens=90):
    """Ask the local model in a background thread (never blocks the UI)."""
    def run():
        try:
            sig.done.emit(tag, ask(model, messages, max_tokens), "")
        except urllib.error.HTTPError as e:
            sig.done.emit(tag, "", "model" if e.code == 404 else "other")
        except Exception:
            sig.done.emit(tag, "", "offline")
    threading.Thread(target=run, daemon=True).start()