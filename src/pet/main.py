import math
import signal
import sys
import time
import random
import context
import chat
from datetime import date
from pathlib import Path
from collections import deque
import llm

from PySide6.QtCore import QDir, QLockFile, Qt, QTimer
from PySide6.QtGui import QActionGroup, QCursor, QGuiApplication, QIcon
from PySide6.QtWidgets import (QApplication, QInputDialog, QLabel, QMenu,
                               QMessageBox, QSystemTrayIcon)

import settings
import system
from animator import Animator
from brain import Brain
from bubble import Bubble

signal.signal(signal.SIGINT, signal.SIG_DFL)

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))


def assets_dir():
    """Prefer an 'assets' folder next to Buddy.exe, else the bundled one."""
    if getattr(sys, "frozen", False):
        side = Path(sys.executable).parent / "assets"
        if (side / "spritesheet.png").exists():
            return side
    return ROOT / "assets"


ASSETS = assets_dir()

SCALE = 1
FEET = 4       # empty rows under her shoes in each frame
SPEED = 3      # pixels per walking step
MARGIN = 15    # how far her transparent area may pass the screen edge
HEAD_Y = 56    # frame row where her hair starts


class Pet(QLabel):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.bubble = Bubble()
        self.setWindowFlags(Qt.FramelessWindowHint
                            | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.anim = Animator(ASSETS / "spritesheet.png",
                             ASSETS / "spritesheet.json", SCALE)
        self.anim.frame_changed.connect(self.setPixmap)
        self.resize(self.anim.fw * SCALE, self.anim.fh * SCALE)

        self.brain = Brain(cfg, sleep_after=90)
        self.brain.days = (date.today()
                           - date.fromisoformat(cfg["first_seen"])).days + 1
        self.brain.play.connect(self.anim.play)
        self.brain.walk.connect(self.start_walk)
        self.brain.say.connect(self.speak)
        self.anim.finished.connect(self.brain.on_finished)

        self._walk_timer = QTimer(self)
        self._walk_timer.timeout.connect(self._walk_step)
        self._fall_timer = QTimer(self)
        self._fall_timer.timeout.connect(self._fall_step)
        self._dir, self._left = 0, 0
        self._vy, self._moved = 0.0, False
        self._press = self._drag = None
        self._follow_until = 0.0
        self.sig = llm.Signals()
        self.sig.done.connect(self._llm_done)
        self.hist = deque(maxlen=8)
        self._thinking, self._pending, self._last_user = False, {}, ""
        self._ai_warned = False
        self._script, self._kind, self._turns = [], "", 0
        self._last_cat, self._cat_secs, self._cat_said = "", 0, {}
        self.brain.woke.connect(self._dream)
        self._app_timer = QTimer(self)
        self._app_timer.timeout.connect(self._watch_app)
        self._app_timer.start(20000)
        self._cpos, self._ctime = QCursor.pos(), time.monotonic()
        self._sense_timer = QTimer(self)
        self._sense_timer.timeout.connect(self._sense)
        self._sense_timer.start(100)

        self.snap_to_ground()
        self.brain.start()
        self._schedule_thought()

    # ---- placement
    def _avail(self):
        return (self.screen()
                or QGuiApplication.primaryScreen()).availableGeometry()

    def ground_y(self):
        a = self._avail()
        return a.y() + a.height() - (self.height() - FEET)

    def snap_to_ground(self):
        self.move(self._avail().center().x() - self.width() // 2,
                  self.ground_y())

    def icon_pixmap(self):
        pm = self.anim.frames["idle_front"][0]
        s = SCALE
        return pm.copy(24 * s, (HEAD_Y - 4) * s, 80 * s, 80 * s).scaled(
            32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation)

    def set_visible(self, on):
        self.brain.state, self.brain.busy = "idle", False
        if on:
            self.show()
            self.snap_to_ground()
            self.anim.play("idle_front")
            self.brain.timer.start(1000)
            self._sense_timer.start(100)
        else:
            for t in (self.brain.timer, self._sense_timer, self._walk_timer,
                      self._fall_timer, self.anim.timer):
                t.stop()
            self.bubble.hide()
            self.hide()

    # ---- speech
    def moveEvent(self, e):
        super().moveEvent(e)
        self.place_bubble()

    def speak(self, text, force=False):
        if (self.cfg.get("quiet") and not force
                and not text.startswith("Reminder:")):
            return
        self.bubble.say(text)
        self.place_bubble()
    def place_bubble(self):
        b = self.bubble
        if not b.isVisible():
            return
        top = 0 if self.brain.state == "held" else HEAD_Y * SCALE
        a = self._avail()
        x = self.x() + self.width() // 2 - b.width() // 2
        y = self.y() + top - b.height() - 2
        b.move(max(a.left(), min(x, a.right() - b.width())), max(a.top(), y))

    # ---- awareness
    def _sense(self):
        want = 500 if self.brain.state == "sleep" else 100
        if self._sense_timer.interval() != want:
            self._sense_timer.setInterval(want)
        now, pos = time.monotonic(), QCursor.pos()
        dt = max(now - self._ctime, 0.001)
        speed = math.hypot(pos.x() - self._cpos.x(),
                           pos.y() - self._cpos.y()) / dt
        self._cpos, self._ctime = pos, now
        dx = pos.x() - (self.x() + self.width() // 2)
        dy = pos.y() - (self.y() + self.height() - 75 * SCALE)
        self.brain.sense(dx, math.hypot(dx, dy), speed)
        if self._follow_until:
            if now >= self._follow_until:
                self._follow_until = 0.0
                self.speak("That was fun!")
            else:
                self.brain.follow(dx)

    # ---- actions
    def start_follow(self):
        self._follow_until = time.monotonic() + 60
        self.speak("Okay, I'll follow you!")

    def focus(self, minutes):
        self.stop_walk()
        self.brain.start_focus(minutes)

    def sleep_now(self):
        self.stop_walk()
        self.brain.sleep_now()

    def ask(self, title, label, items=None):
        dlg = QInputDialog()
        dlg.setWindowTitle(title)
        dlg.setLabelText(label)
        dlg.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        if items:
            dlg.setComboBoxItems(items)
        if not dlg.exec():
            return None
        return dlg.textValue().strip()

    def react(self, anim, text):
        self.stop_walk()
        b = self.brain
        b.state, b.busy, b.quiet, b.away = "idle", False, 0, False
        if anim:
            b._one_shot(anim)
        else:
            self.anim.play("idle_front")
        if text:
            self.speak(text, force=True)

    def talk(self):
        text = self.ask("Buddy", "Say something to Buddy:")
        if not text:
            return
        r = chat.respond(text, self.brain)
        self.brain.add_bond(1)
        if r.get("llm") and self.cfg.get("ai") and not self._thinking:
            self._think_ai("chat", text, r)
        else:
            self._deliver(r)

    def _deliver(self, r):
        self.react(r.get("anim"), r["say"])
        do = r.get("do")
        if do == "follow":
            self.start_follow()
        elif do == "focus":
            self.focus(r["minutes"])
        elif do == "sleep":
            QTimer.singleShot(2500, self.sleep_now)
        elif do == "rps":
            QTimer.singleShot(400, self.play_rps)
        elif do == "create":
            self._create(r["kind"], r.get("topic", ""))

    def _think_ai(self, tag, text, r):
        self._thinking, self._pending, self._last_user = True, r, text
        if tag == "chat":
            self.speak("Hmm, let me think...", force=True)
        msgs = [{"role": "system",
                 "content": llm.persona(self.brain, r.get("hint", ""))}]
        if tag == "chat":
            msgs += list(self.hist)
        msgs.append({"role": "user", "content": text})
        llm.start(tag, self.cfg["model"], msgs, self.sig)

    def _ai_error(self, err):
        if self._ai_warned:
            return
        self._ai_warned = True
        msg = {"offline": "My AI brain isn't running. Start Ollama to unlock it!",
               "model": f"I need my model. Run: ollama pull {self.cfg['model']}"
               }.get(err, "My AI brain hiccuped.")
        QTimer.singleShot(3000, lambda: self.speak(msg, force=True))

    def _schedule_thought(self):
        QTimer.singleShot(random.randint(40, 70) * 60_000, self._thought)

    def _llm_done(self, tag, text, err):
        if tag != "learn":
            self._thinking = False
        if tag == "learn":
            self._learn_done(text)
            return
        if tag == "script":
            steps = llm.parse_script(text) if text else []
            if not steps and text:
                steps = [(None, ln.strip()[:140])
                         for ln in text.splitlines() if ln.strip()][:6]
            if not steps:
                self._ai_error(err)
                steps = chat.fallback_script(self._kind)
            self.play_script(steps)
            return
        reply, anim = llm.parse(text) if text else ("", None)
        if tag == "thought":
            b = self.brain
            if reply and b.state == "idle" and not b.busy and not b.performing:
                if anim:
                    b._one_shot(anim)
                self.speak(reply)
            return
        if not reply:
            self._ai_error(err)
            self._deliver(self._pending)
            return
        self.hist.append({"role": "user", "content": self._last_user})
        self.hist.append({"role": "assistant", "content": reply})
        self.react(anim, reply)
        self._after_chat()

    STYLES = ("a tiny surprising fun fact", "a haiku about this moment",
              "a gentle playful tease", "a sincere compliment",
              "a quirky shower thought", "a fun would-you-rather question",
              "encouragement for what I'm doing right now")

    def _thought(self):
        self._schedule_thought()
        b = self.brain
        if (self.cfg.get("ai") and self.cfg.get("smart_chatter")
                and not self._thinking and self.isVisible()
                and not self.cfg.get("quiet") and b.state == "idle"
                and not b.busy and not b.focus_until and not b.performing
                and system.idle_seconds() < 120):
            self._think_ai(
                "thought",
                "(Say one short, original thing to me right now in this "
                "style: " + random.choice(self.STYLES) + ". Fit the moment. "
                "Maximum 25 words.)", {})

    # ---- creative performances
    def _create(self, kind, topic):
        self._kind = kind
        if not self.cfg.get("ai") or self._thinking:
            self.play_script(chat.fallback_script(kind))
            return
        self._thinking = True
        self.speak("Ooh, let me think of something...", force=True)
        msgs = [{"role": "system",
                 "content": llm.persona(self.brain, chat_mode=False)},
                {"role": "user", "content": llm.script_prompt(kind, topic)}]
        llm.start("script", self.cfg["model"], msgs, self.sig,
                  max_tokens=220, temp=0.95)

    def play_script(self, steps):
        self._script = list(steps)
        self.brain.performing = True
        self._script_next()

    def _script_next(self):
        if not self._script:
            self.brain.performing = False
            return
        anim, text = self._script.pop(0)
        self.react(anim, text)
        wait = 2200 + 70 * len(text)
        if self._kind == "riddle" and self._script:
            wait += 5000                      # time to guess
        QTimer.singleShot(wait, self._script_next)

    def _dream(self):
        self._create("dream", "")

    # ---- learning and awareness
    def _after_chat(self):
        self._turns += 1
        if self._turns % 3 or not (self.cfg.get("ai") and self.cfg.get("learn")):
            return
        convo = "\n".join(
            f"{'User' if m['role'] == 'user' else 'Buddy'}: {m['content']}"
            for m in self.hist)
        msgs = [{"role": "user", "content":
                 "Conversation:\n" + convo + "\n\nList up to 2 short facts the "
                 "USER explicitly stated about themselves (preferences, "
                 "hobbies, studies, pets, goals). Skip health, money, "
                 "passwords and private details about other people. One fact "
                 "per line, no numbering, or reply exactly NONE."}]
        llm.start("learn", self.cfg["model"], msgs, self.sig,
                  max_tokens=60, temp=0.2)

    def _learn_done(self, text):
        mem = self.cfg.setdefault("memories", [])
        for line in (text or "").splitlines():
            fact = line.strip(" -*\t")[:100]
            if (len(fact) < 4 or fact.upper().startswith("NONE")
                    or fact.lower() in [m.lower() for m in mem]):
                continue
            mem.append(fact)
        del mem[:-30]

    def _watch_app(self):
        b = self.brain
        if not self.cfg.get("app_aware") or not self.isVisible():
            b.app = ""
            return
        cat = context.category(system.active_window_title())
        b.app = cat
        if cat and cat == self._last_cat:
            self._cat_secs += 20
        else:
            self._last_cat, self._cat_secs = cat, 0
        now = time.monotonic()
        if (cat and self._cat_secs >= 60
                and now - self._cat_said.get(cat, -1e9) > 1500
                and b.state == "idle" and not b.busy and not b.performing
                and not b.focus_until and not self.cfg.get("quiet")):
            self._cat_said[cat] = now
            self.speak(random.choice(context.COMMENTS[cat]))

    def play_rps(self):
        items = ["Rock", "Paper", "Scissors"]
        mine = self.ask("Rock Paper Scissors", "Your move:", items)
        if not mine:
            return
        hers = random.choice(items)
        r = (items.index(mine) - items.index(hers)) % 3   # 1 you, 2 me, 0 draw
        score = self.cfg["rps"]
        score[{1: 0, 2: 1, 0: 2}[r]] += 1
        msg, anim = {1: ("You win! Nice one.", "surprised"),
                     2: ("I win! Hehe.", "happy_hop"),
                     0: ("A draw! Again?", "wave")}[r]
        self.brain.add_bond(1)
        self.react(anim, f"You: {mine} | Me: {hers}. {msg} "
                         f"(you {score[0]} - me {score[1]})")
        
    # ---- walking
    def start_walk(self, direction, distance):
        self._dir, self._left = direction, distance
        self.anim.play("walk_right" if direction > 0 else "walk_left")
        self._walk_timer.start(30)

    def stop_walk(self):
        self._walk_timer.stop()

    def _walk_step(self):
        a = self._avail()
        x = self.x() + self._dir * SPEED
        if (x < a.left() - MARGIN or self._left <= 0
                or x + self.width() > a.right() + 1 + MARGIN):
            self._walk_timer.stop()
            self.brain.on_walk_done()
            return
        self.move(x, self.y())
        self._left -= SPEED

    # ---- falling
    def start_fall(self):
        gy = self.ground_y()
        dist = gy - self.y()
        self.brain.released(dist)
        if dist <= 4:
            self.move(self.x(), gy)
            self.brain.landed()
            return
        self._vy = 0.0
        self._fall_timer.start(16)

    def _fall_step(self):
        self._vy += 1.6
        y = self.y() + int(self._vy)
        gy = self.ground_y()
        if y >= gy:
            self._fall_timer.stop()
            self.move(self.x(), gy)
            self.brain.landed()
        else:
            self.move(self.x(), y)

    # ---- mouse
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._script = []
            self.brain.performing = False
            self._fall_timer.stop()
            self.stop_walk()
            self.brain.interrupt()
            self._press = e.globalPosition().toPoint()
            self._drag = self._press - self.frameGeometry().topLeft()
            self._moved = False

    def mouseMoveEvent(self, e):
        if self._drag is None:
            return
        pos = e.globalPosition().toPoint()
        if not self._moved and (pos - self._press).manhattanLength() > 6:
            self._moved = True
            self.brain.grabbed()
        if self._moved:
            self.move(pos - self._drag)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or self._drag is None:
            return
        self._drag = None
        if self._moved:
            self._moved = False
            self.start_fall()
        elif self.y() < self.ground_y() - 4:
            self.start_fall()
        else:
            self.brain.click()

    def contextMenuEvent(self, e):
        b = self.brain
        m = QMenu(self)
        m.addAction(f"Mood: {b.mood()} | Bond {b.bond_level()} | "
                    f"Day {b.days} | Pets {self.cfg['pets']}").setEnabled(False)
        m.addAction("Talk to Buddy...", self.talk)
        m.addAction("Play rock-paper-scissors", self.play_rps)
        cm = m.addMenu("Creative corner")
        for label, kind in (("Tell me a story", "story"),
                            ("Write a poem", "poem"), ("Haiku", "haiku"),
                            ("Riddle", "riddle"), ("Dance for me", "dance"),
                            ("Fun fact", "fact"),
                            ("Roast me gently", "roast"),
                            ("Compliment me", "compliment")):
            cm.addAction(label, lambda checked=False, k=kind:
                         self._create(k, ""))
        m.addAction("Follow my cursor (60 s)", self.start_follow)
        m.addAction("Focus 25 min", lambda: self.focus(25))
        m.addAction("Sleep now", self.sleep_now)
        m.addAction("Walk now", lambda: (self.stop_walk(), b._start_walk()))
        m.addSeparator()
        m.addAction("Hide (use tray icon to bring back)",
                    lambda: self.set_visible(False))
        m.addAction("Quit", QApplication.quit)
        m.exec(e.globalPos())


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Buddy")
    app.setQuitOnLastWindowClosed(False)
    lock = QLockFile(QDir.temp().filePath("desktoppet.lock"))
    if not lock.tryLock(100):
        return  
    if not ((ASSETS / "spritesheet.png").exists()
            and (ASSETS / "spritesheet.json").exists()):
        QMessageBox.critical(
            None, "Buddy",
            "Sprite sheet not found.\n\nPut spritesheet.png and "
            "spritesheet.json in the 'assets' folder next to Buddy.exe "
            "(see README.md).")
        return                              # already running
    system.low_priority()
    cfg = settings.load()
    pet = Pet(cfg)
    pet.show()

    tray = QSystemTrayIcon(QIcon(pet.icon_pixmap()), app)
    menu = QMenu()
    toggle = menu.addAction("Hide her")

    def flip():
        pet.set_visible(not pet.isVisible())

    toggle.triggered.connect(lambda: flip())
    menu.aboutToShow.connect(lambda: toggle.setText(
        "Hide her" if pet.isVisible() else "Show her"))
    quiet = menu.addAction("Quiet mode (no speech)")
    quiet.setCheckable(True)
    quiet.setChecked(bool(cfg["quiet"]))
    quiet.toggled.connect(lambda v: cfg.update(quiet=v))
    menu.addAction("Focus 25 min", lambda: pet.focus(25))
    menu.addAction("Talk to Buddy...", pet.talk)
    ai = menu.addAction("Smart AI chat (needs Ollama)")
    ai.setCheckable(True)
    ai.setChecked(bool(cfg["ai"]))
    ai.toggled.connect(lambda v: cfg.update(ai=v))
    chatter = menu.addAction("Smart chatter (about hourly)")
    chatter.setCheckable(True)
    chatter.setChecked(bool(cfg["smart_chatter"]))
    chatter.toggled.connect(lambda v: cfg.update(smart_chatter=v))
    mm = menu.addMenu("AI model")
    learn = menu.addAction("Learn about me from chats")
    learn.setCheckable(True)
    learn.setChecked(bool(cfg["learn"]))
    learn.toggled.connect(lambda v: cfg.update(learn=v))
    appaware = menu.addAction("Notice what kind of app I'm using")
    appaware.setCheckable(True)
    appaware.setChecked(bool(cfg["app_aware"]))
    appaware.toggled.connect(lambda v: cfg.update(app_aware=v))
    grp = QActionGroup(mm)
    for mname in ("llama3.2:1b", "llama3.2:3b", "gemma3:4b"):
        act = mm.addAction(mname)
        act.setCheckable(True)
        grp.addAction(act)
        act.setChecked(cfg["model"] == mname)
        act.triggered.connect(lambda checked=False, n=mname: cfg.update(model=n))
    auto = menu.addAction("Start with Windows")
    auto.setCheckable(True)
    auto.setChecked(system.autostart_enabled())
    auto.toggled.connect(system.set_autostart)
    menu.addSeparator()
    menu.addAction("Quit", app.quit)
    tray.setContextMenu(menu)
    tray.setToolTip("Buddy")
    tray.activated.connect(
        lambda r: flip() if r == QSystemTrayIcon.Trigger else None)
    tray.show()

    trim = QTimer()
    trim.timeout.connect(system.trim_memory)
    trim.start(120_000)
    QTimer.singleShot(3000, system.trim_memory)
    app.aboutToQuit.connect(lambda: settings.save(cfg))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()