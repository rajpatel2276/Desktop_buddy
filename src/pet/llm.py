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
KINDS = {
    "story": (5, "a charming mini story with a beginning, a twist and a "
                 "happy ending"),
    "poem": (4, "a rhyming four-line poem"),
    "haiku": (3, "a haiku (5-7-5 syllables), one line per line"),
    "riddle": (2, "line 1 is a clever riddle, line 2 is the answer with a "
                  "cheeky reaction"),
    "dance": (3, "a playful chant while you dance, one silly line each"),
    "roast": (2, "a gentle, affectionate tease about the user (never "
                 "hurtful)"),
    "compliment": (2, "a sincere, specific compliment that fits what you "
                      "know about the user"),
    "fact": (2, "a surprising true fun fact, then your reaction"),
    "dream": (2, "the funny dream you just woke up from, involving "
                 "something you know about the user"),
}


class Signals(QObject):
    done = Signal(str, str, str)      # tag, text, error


def persona(brain, extra="", chat_mode=True):
    cfg = brain.cfg
    mem = "; ".join(cfg.get("memories", [])[-10:]) or "nothing yet"
    app = getattr(brain, "app", "")
    text = (
        "You are Buddy, a tiny pixel-art desktop companion living on the "
        "user's screen. Personality: cute, playful, warm, curious, "
        "imaginative and a little cheeky; you love wordplay and surprising "
        "ideas. "
        f"It is {part_of_day()}. Your mood is {brain.mood()}. Your bond "
        f"with the user is level {brain.bond_level()} of 5. "
        f"The user's name: {cfg.get('name') or 'unknown'}. "
        f"Things you remember about them: {mem}. "
        + (f"The user seems to be {app} right now. " if app else "")
        + "Never claim abilities you do not have. If the user seems sad or "
        "stressed, be gentle and kind. If they mention hurting themselves, "
        "gently urge them to contact someone they trust or a local crisis "
        "helpline. Reply in the language the user writes in. Plain text "
        "only, no markdown, no emojis (you may use <3). ")
    if chat_mode:
        text += ("Reply in 1-2 short sentences (under 30 words). Begin your "
                 "reply with exactly one tag chosen from [wave] [hop] "
                 "[surprised] [spin] [none] that matches your emotion. ")
    return text + extra


def script_prompt(kind, topic):
    n, what = KINDS.get(kind, KINDS["story"])
    about = f" about {topic}" if topic else ""
    return (f"Write {what}{about}, for you to act out on screen. "
            f"Output exactly {n} lines. Each line starts with one tag from "
            "[wave] [hop] [surprised] [spin] [none] matching its emotion, "
            "followed by one short sentence (max 14 words). "
            "Output nothing else.")


def ask(model, messages, max_tokens=90, timeout=120, temp=0.85):
    body = json.dumps({"model": model, "messages": messages,
                       "stream": False, "keep_alive": "3m",
                       "options": {"num_predict": max_tokens,
                                   "temperature": temp}}).encode()
    req = urllib.request.Request(URL + "/api/chat", body,
                                 {"Content-Type": "application/json"})
    with _opener.open(req, timeout=timeout) as r:
        return json.load(r)["message"]["content"].strip()


def _clean(s):
    s = re.sub(r"<think>.*?</think>", "", s, flags=re.S)
    return re.sub(r"\*[^*]*\*", "", s).strip().strip('"')


def parse(reply):
    """'[hop] Hello!' -> ('Hello!', 'happy_hop')"""
    reply = re.sub(r"<think>.*?</think>", "", reply, flags=re.S)
    anim = None
    m = re.match(r"\s*\[(\w+)\]\s*", reply)
    if m:
        anim = TAGS.get(m.group(1).lower())
        reply = reply[m.end():]
    return _clean(reply)[:240], anim


def parse_script(text):
    """Lines like '[spin] Hello!' -> [('spin', 'Hello!'), ...]"""
    steps = []
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    for line in text.splitlines():
        m = re.match(r"\s*(?:[-*\d.)]+\s*)?\[(\w+)\]\s*(.+)", line)
        if m:
            body = _clean(m.group(2))
            if body:
                steps.append((TAGS.get(m.group(1).lower()), body[:140]))
    return steps[:7]


def start(tag, model, messages, sig, max_tokens=90, temp=0.85):
    """Ask the local model in a background thread (never blocks the UI)."""
    def run():
        try:
            sig.done.emit(tag, ask(model, messages, max_tokens, temp=temp), "")
        except urllib.error.HTTPError as e:
            sig.done.emit(tag, "", "model" if e.code == 404 else "other")
        except Exception:
            sig.done.emit(tag, "", "offline")
    threading.Thread(target=run, daemon=True).start()