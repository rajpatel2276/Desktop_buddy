import random
import re
from datetime import datetime

from brain import part_of_day

JOKES = [
    "Why do programmers prefer dark mode? Because light attracts bugs!",
    "I would tell you a UDP joke, but you might not get it.",
    "Why did the pixel go to school? To get a little more resolution!",
    "How do you comfort a JavaScript bug? You console it.",
    "Why was the laptop cold? It left its Windows open!",
]
CARE = [
    "I'm here with you. Want to take a short break together?",
    "That sounds heavy. Drink some water and breathe slowly with me.",
    "You're doing better than you think. I'm right here.",
]
FALLBACK = ["Tell me more!", "Hehe, I like talking with you.",
            "Hmm, interesting!", "I'm listening."]
MOOD = {
    "sleepy": "A little sleepy... but happy you're here.",
    "bored": "Kind of bored! Want to play a game?",
    "happy": "Super happy! You're here <3",
    "lonely": "I missed you a little. Glad you're here.",
    "calm": "Calm and cozy. How about you?",
}
HELP = ("Try: 'tell me a story about a dragon', 'write a poem', 'dance for "
        "me', 'give me a riddle', 'remind me in 10 minutes to stretch', "
        "'my name is ...', 'remember that I like tea', 'focus 25', "
        "'follow me', 'play a game', 'what time is it'. Or just chat!")
CRISIS = re.compile(r"\b(kill myself|suicide|suicidal|end my life|want to die"
                    r"|self[- ]?harm|hurt myself)\b")
CREATIVE = {"story": "story", "poem": "poem", "haiku": "haiku",
            "riddle": "riddle", "dance": "dance", "perform": "dance",
            "roast": "roast", "compliment": "compliment",
            "fun fact": "fact"}
SCRIPTS = {
    "story": [("wave", "Once upon a time, a tiny pixel woke up on a big screen."),
              ("surprised", "It found a whole world of windows to explore!"),
              ("spin", "It danced across the taskbar every single day."),
              ("happy_hop", "And it lived happily ever after, with you.")],
    "poem": [("wave", "Little pixel, small and bright,"),
             ("spin", "Dancing in the screen's soft light,"),
             ("happy_hop", "Every click a happy cheer,"),
             ("wave", "Thanks for keeping me right here.")],
    "haiku": [("wave", "Soft screen glowing warm"),
              (None, "A tiny buddy waits here"),
              ("happy_hop", "Click me, say hello")],
    "riddle": [("wave", "What has keys but opens no doors?"),
               ("happy_hop", "A keyboard! Hehe.")],
    "dance": [("spin", "La la la!"), ("happy_hop", "Dance party!"),
              ("wave", "Now it's your turn!")],
    "roast": [("wave", "You say 'five more minutes' and mean fifty. "
                       "I admire the confidence!")],
    "compliment": [("happy_hop", "You're doing great, and you're kind to "
                                 "keep me company <3")],
    "fact": [("surprised", "Fun fact: honey never spoils!"),
             ("happy_hop", "Sweet, right?")],
    "dream": [("surprised", "I dreamed I was a giant pixel chasing a cursor!")],
}


def fallback_script(kind):
    return SCRIPTS.get(kind, SCRIPTS["story"])


def respond(text, brain):
    """Returns a dict: say, anim, do, minutes, hint.
    llm=True means: let the AI answer if it is available."""
    cfg, t = brain.cfg, text.strip()
    low = t.lower()
    name = cfg.get("name", "")

    if CRISIS.search(low):                       # always fixed, never the AI
        return {"say": "I'm only a little desktop buddy, but I care about "
                       "you. Please reach out to someone you trust or a "
                       "local crisis helpline right now. You matter.",
                "anim": "wave"}

    m = re.search(r"(?:my name is|call me|i am called|i'm called)\s+"
                  r"([A-Za-z][A-Za-z' -]{0,20})", t, re.I)
    if m:
        cfg["name"] = m.group(1).strip().title()
        return {"say": f"Nice to meet you, {cfg['name']}! I'll remember "
                       f"that.", "anim": "happy_hop"}

    m = re.match(r"remember(?: that)?\s+(.+)", t, re.I)
    if m:
        mem = cfg.setdefault("memories", [])
        mem.append(m.group(1).strip()[:120])
        del mem[:-30]
        return {"say": "Got it, I'll remember that!", "anim": "happy_hop"}
    if re.search(r"forget (everything|all)", low):
        cfg["memories"] = []
        return {"say": "Okay, my memory is clean. Fresh start!",
                "anim": "surprised"}
    if re.search(r"what do you (remember|know about me)", low):
        mem = cfg.get("memories", [])
        return {"say": ("I remember: " + "; ".join(mem[-5:])) if mem else
                "Nothing yet. Tell me 'remember that ...'!"}

    m = re.search(r"remind me (?:in|after)\s+(\d+)\s*"
                  r"(sec|second|min|minute|hour|hr)s?\b\s*"
                  r"(?:to|about|that)?\s*(.*)", t, re.I)
    if m:
        n, unit = int(m.group(1)), m.group(2).lower()
        mult = (1 if unit.startswith("sec")
                else 60 if unit.startswith("min") else 3600)
        brain.add_reminder(min(n * mult, 86400),
                           m.group(3).strip() or "time's up!")
        return {"say": f"Okay! I'll remind you in {n} {unit}"
                       f"{'' if n == 1 else 's'}.", "anim": "happy_hop"}

    m = re.match(r"(?:let'?s |start |begin )?(?:focus|pomodoro|study)\b\D*(\d+)?",
                 low)
    if m:
        mins = min(int(m.group(1) or 25), 180)
        return {"say": f"Focus for {mins} minutes. You've got this!",
                "do": "focus", "minutes": mins}
    if re.search(r"follow me|come here|come with me", low):
        return {"say": "Coming!", "do": "follow"}
    if re.search(r"good ?night|go to sleep|take a nap", low):
        return {"say": "Sweet dreams! Zzz...", "do": "sleep"}
    if re.search(r"rock.?paper|\brps\b|play a game|\bgame\b", low):
        return {"say": "Let's play!", "do": "rps", "anim": "wave"}
    if re.search(r"what('s| is)? (the )?(date|day)|today'?s date", low):
        return {"say": f"Today is {datetime.now():%A, %d %B}."}
    if re.search(r"\btime\b", low):
        return {"say": f"It's {datetime.now():%I:%M %p}."}
    if re.search(r"\bhelp\b|what can you do", low):
        return {"say": HELP}
    if re.search(r"\b(bond|friendship)\b", low):
        return {"say": f"Our bond is level {brain.bond_level()}!",
                "anim": "happy_hop"}

    m = re.search(r"\b(story|poem|haiku|riddle|dance|perform|roast"
                  r"|compliment|fun fact)\b", low)
    if m and not re.search(r"\b(remind|remember)\b", low):
        topic = re.search(r"\b(?:about|on|of)\s+(.+)$", t, re.I)
        return {"say": "", "do": "create", "kind": CREATIVE[m.group(1)],
                "topic": topic.group(1).strip()[:80] if topic else ""}

    # ---- conversational: the AI answers when available
    if re.search(r"\bjokes?\b", low):
        return {"say": random.choice(JOKES), "anim": "happy_hop", "llm": True,
                "hint": "The user wants a joke: tell one short, clean, "
                        "original joke."}
    if re.search(r"how are you|how'?s it going|you ok", low):
        return {"say": MOOD[brain.mood()], "anim": "wave", "llm": True,
                "hint": f"Tell them honestly how you feel (mood: "
                        f"{brain.mood()})."}
    if re.match(r"(hi|hello|hey|yo)\b", low):
        return {"say": f"Hi{', ' + name if name else ''}! How's your "
                       f"{part_of_day()} going?", "anim": "wave", "llm": True}
    if re.search(r"thank", low):
        return {"say": "Anytime!", "anim": "happy_hop", "llm": True}
    if re.search(r"love you|like you|you'?re (cute|great|awesome|the best)",
                 low):
        return {"say": "Aww, <3 <3 <3", "anim": "happy_hop", "llm": True}
    if re.search(r"\b(sad|lonely|depressed|down|upset|crying|anxious"
                 r"|stressed|overwhelmed|exhausted|tired)\b", low):
        return {"say": random.choice(CARE), "anim": "wave", "llm": True,
                "hint": "The user may be struggling: be gentle, validate "
                        "their feeling and suggest one tiny kind step."}
    if re.search(r"who are you|your name", low):
        return {"say": "I'm Buddy, your desktop companion!", "anim": "wave",
                "llm": True}
    return {"say": random.choice(FALLBACK), "llm": True}