CATS = [
    ("coding", ("visual studio code", "pycharm", "powershell", "terminal",
                "command prompt", "github", "stack overflow", "jupyter")),
    ("video", ("youtube", "netflix", "prime video", "vlc", "hotstar",
               "twitch")),
    ("chatting", ("whatsapp", "telegram", "discord", "slack", "teams",
                  "messenger", "gmail", "outlook")),
    ("writing/docs", ("word", "docs", "powerpoint", "excel", "notion",
                      "onenote", ".pdf", "sheets", "slides")),
    ("music", ("spotify", "soundcloud", "music")),
    ("browsing", ("chrome", "edge", "firefox", "brave", "opera")),
]

COMMENTS = {
    "coding": ["Coding time! Don't forget to save.",
               "Bug hunting? I believe in you!", "Commit early, commit often!"],
    "video": ["Ooh, what are we watching?", "Popcorn time!",
              "Remember to blink!"],
    "chatting": ["Chatting with friends? Say hi from me!", "Typing away!"],
    "writing/docs": ["Writing something? Looking good!",
                     "So productive! I'm proud of you."],
    "music": ["Nice tunes! I'm bouncing.", "Music makes everything better."],
    "browsing": ["Down a rabbit hole?", "So many tabs... I'm dizzy!"],
}


def category(title):
    """Only this broad category is ever used; the title is never stored."""
    low = title.lower()
    for cat, keys in CATS:
        if any(k in low for k in keys):
            return cat
    return ""