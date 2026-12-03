import math
import signal
import sys
import time
import random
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

    def _llm_done(self, tag, text, err):
        self._thinking = False
        reply, anim = llm.parse(text) if text else ("", None)
        if tag == "thought":
            b = self.brain
            if reply and b.state == "idle" and not b.busy:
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

    def _thought(self):
        self._schedule_thought()
        b = self.brain
        if (self.cfg.get("ai") and self.cfg.get("smart_chatter")
                and not self._thinking and self.isVisible()
                and not self.cfg.get("quiet") and b.state == "idle"
                and not b.busy and not b.focus_until
                and system.idle_seconds() < 120):
            self._think_ai(
                "thought",
                "(Say one short, original, playful thing to me right now: an "
                "observation, a tiny fun fact, a compliment or a gentle nudge "
                "that fits the moment. Do not ask a question.)", {})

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