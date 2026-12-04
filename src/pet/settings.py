import json
import os
from datetime import date

PATH = os.path.join(os.environ.get("APPDATA", "."),
                    "DesktopPet", "settings.json")

def load():
    cfg = {"quiet": False, "pets": 0, "name": "", "bond": 0,
           "hours": [0] * 24, "reminders": [], "rps": [0, 0, 0],
           "memories": [], "ai": True, "smart_chatter": False,
           "learn": True, "app_aware": False,
           "model": "llama3.2:3b",
           "first_seen": date.today().isoformat()}
    try:
        with open(PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except Exception:
        pass
    return cfg

def save(cfg):
    try:
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        with open(PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f)
    except Exception:
        pass