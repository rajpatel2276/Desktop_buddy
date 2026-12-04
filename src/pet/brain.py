import random
import time
from datetime import datetime
from PySide6.QtCore import QObject, QTimer, Signal
import system
from lines import pick

LOOP_FOR = {"idle": "idle_front", "sleep": "sleep",
            "held": "dragged", "fall": "idle_front"}

def part_of_day():
    h = datetime.now().hour
    if 5 <= h < 12:
        return "morning"
    if 12 <= h < 18:
        return "afternoon"
    if 18 <= h < 23:
        return "evening"
    return "night"

class Brain(QObject):
    play = Signal(str)
    walk = Signal(int, int)
    say = Signal(str)
    woke = Signal()

    def __init__(self, cfg, sleep_after=90):
        super().__init__()
        self.cfg, self.days = cfg, 1
        self.state = "idle"   # idle | walk | sleep | held | fall
        self.busy = False
        self.away = False
        self.quiet = 0
        self.slept = 0
        self.sleep_after = sleep_after
        self.energy, self.happy, self.bored = 80.0, 50.0, 20.0
        self.clicks = []
        self.cdx, self.cdist, self.near = 0.0, 9999.0, 0.0
        self.focus_until = 0.0
        now = time.monotonic()
        self.t_say = self.t_scare = self.t_hi = -1e9
        self.t_bat = self.t_batsay = -1e9
        self.t_break = self.t_late = now
        self.t_min, self.t_habit = now, -1e9
        self.performing, self.app = False, ""
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.think)

    def start(self):
        self.play.emit(LOOP_FOR[self.state])
        self.timer.start(1000)
        QTimer.singleShot(1500, self._hello)

    def _hello(self):
        gap = time.time() - self.cfg.get("last_run", time.time())
        if self.days in (7, 30, 100, 365):
            self.say.emit(f"Day {self.days} together! <3")
            self.t_say = time.monotonic()
        elif gap > 18 * 3600:
            self._say("missed", force=True)
        else:
            self._say("greet_" + part_of_day(), force=True)

    def _say(self, kind, p=1.0, cooldown=6.0, force=False):
        now = time.monotonic()
        if not force and (random.random() > p or now - self.t_say < cooldown):
            return
        self.t_say = now
        text = pick(kind)
        name = self.cfg.get("name")
        if (name and text.endswith("!") and kind in (
                "greet_morning", "greet_afternoon", "greet_evening",
                "back", "wake", "missed")):
            text = f"{text[:-1]}, {name}!"
        self.say.emit(text)

    def _say_text(self, text):
        self.t_say = time.monotonic()
        self.say.emit(text)

    def _tick_mood(self):
        if self.state == "sleep":
            self.energy = min(100, self.energy + 1.0)
        else:
            drain = 0.2 if part_of_day() == "night" else 0.1
            self.energy = max(0, self.energy - drain)
            self.bored = min(100, self.bored + 0.4)
            self.happy = max(0, self.happy - 0.05)

    def think(self):
        self._tick_mood()
        if self.state in ("held", "fall"):
            return
        if self.performing:
            return
        now = time.monotonic()
        idle = system.idle_seconds()
        if now - self.t_min >= 60:
            self.t_min = now
            self.cfg["last_run"] = time.time()
            if idle < 60:
                h = datetime.now().hour
                self.cfg["hours"][h] += 1
                self._habit_comment(h)
        self._check_reminders()
        if self.away and idle < 3:                       # you came back
            self.away, self.state, self.quiet = False, "idle", 0
            self._one_shot("wave")
            self._say("back", force=True)
            return
        if (idle > 180 and self.state == "idle" and not self.busy
                and not self.away and not self.focus_until):
            self.away, self.state, self.slept = True, "sleep", 0
            self.play.emit("sleep")                      # you left: she naps
            return
        self.quiet += 1
        night = part_of_day() == "night"
        if self.state == "sleep":
            self.slept += 1
            if (self.slept >= 30 and self.energy >= 90
                    and not night and not self.away):
                self.state, self.quiet = "idle", 0
                if self.slept >= 90 and random.random() < 0.7:
                    self.woke.emit()          # she tells you her dream
                else:
                    self._one_shot("wave")
                    self._say("wake", force=True)
            return
        if self.busy or self.state == "walk":
            return
        if self.focus_until:                             # quiet focus mode
            if now >= self.focus_until:
                self.focus_until = 0.0
                self.happy = min(100, self.happy + 20)
                self.add_bond(5)
                self._one_shot("happy_hop")
                self._say("focus_done", force=True)
            return
        if now - self.t_bat > 60:
            self.t_bat = now
            b = system.battery()
            if b and b[0] <= 20 and not b[1] and now - self.t_batsay > 600:
                self.t_batsay = now
                self._say("battery", force=True)
                return
        limit = int((40 if night else self.sleep_after)
                    * (0.6 + 0.9 * self.usual()))
        if self.energy < 20 or self.quiet >= limit:
            self.state, self.slept = "sleep", 0
            self.play.emit("sleep")
            self._say("sleepy", force=True)
            return
        if now - self.t_break > 45 * 60:
            self.t_break = now
            self._one_shot("wave")
            self._say("break", force=True)
            return
        if night and now - self.t_late > 20 * 60:
            self.t_late = now
            self._say("late", force=True)
            return
        if (self.cdist < 600 and abs(self.cdx) > 140 and self.bored > 30
                and random.random() < 0.06):
            self.state = "walk"
            self._say("follow", p=0.7)
            self.walk.emit(1 if self.cdx > 0 else -1,
                           int(min(abs(self.cdx) - 90, 500)))
            return
        roll = random.random()
        p_walk = 0.03 + self.bored * 0.001
        p_play = 0.01 + self.happy * 0.0004
        if roll < p_walk:
            self._start_walk()
        elif roll < p_walk + p_play:
            self._one_shot(random.choice(["wave", "spin", "happy_hop"]))
        elif roll < p_walk + p_play + 0.012:
            if self.bored > 60:
                kind = "bored"
            elif self.bond_level() >= 3 and random.random() < 0.4:
                kind = "affection"
            else:
                kind = "idle_" + part_of_day()
            self._say(kind, cooldown=20)


    def mood(self):
        if self.energy < 30:
            return "sleepy"
        if self.bored > 70:
            return "bored"
        if self.happy > 70:
            return "happy"
        if self.quiet > 600:
            return "lonely"
        return "calm"

    def bond_level(self):
        b = self.cfg.get("bond", 0)
        return 1 + sum(b >= t for t in (20, 60, 150, 400))

    def add_bond(self, n=1):
        before = self.bond_level()
        self.cfg["bond"] = self.cfg.get("bond", 0) + n
        after = self.bond_level()
        if after > before:
            QTimer.singleShot(1800, lambda: self._say_text(
                f"We're closer now! Bond level {after} <3"))

    def usual(self, h=None):
        """0..1: how much you usually use the PC at this hour."""
        hrs = self.cfg["hours"]
        if sum(hrs) < 300:
            return 0.5
        h = datetime.now().hour if h is None else h
        return hrs[h] / max(hrs)

    def _habit_comment(self, h):
        now = time.monotonic()
        if (self.state != "idle" or self.busy or self.focus_until
                or sum(self.cfg["hours"]) < 300 or now - self.t_habit < 3600
                or self.usual(h) >= 0.08):
            return
        self.t_habit = now
        name = self.cfg.get("name")
        self._say_text("You're up at an unusual time"
                       + (f", {name}" if name else "") + "...")

    def add_reminder(self, seconds, text):
        self.cfg["reminders"].append([time.time() + seconds, text])

    def _check_reminders(self):
        if self.state not in ("idle", "sleep") or self.busy:
            return
        now = time.time()
        for r in self.cfg["reminders"]:
            if r[0] <= now:
                self.cfg["reminders"].remove(r)
                self.state, self.away, self.quiet = "idle", False, 0
                self._one_shot("wave")
                self._say_text(f"Reminder: {r[1]}")
                return

    def sense(self, dx, dist, speed):
        self.cdx, self.cdist = dx, dist
        if (self.state in ("held", "fall", "sleep", "walk") or self.busy
                or self.focus_until or self.performing):
            self.near = 0.0
            return
        now = time.monotonic()
        if speed > 2500 and dist < 220 and now - self.t_scare > 12:
            self.t_scare, self.quiet = now, 0
            self._one_shot("surprised")
            self._say("scare", force=True)
            return
        if dist < 130:
            self.near += 0.1
            if self.near > 4 and now - self.t_hi > 40:
                self.near, self.t_hi, self.quiet = 0.0, now, 0
                self.happy = min(100, self.happy + 10)
                self._one_shot("wave")
                self._say("near", force=True)
        else:
            self.near = 0.0

    def follow(self, dx):
        if self.state == "idle" and not self.busy and abs(dx) > 120:
            self.state = "walk"
            self.walk.emit(1 if dx > 0 else -1, int(min(abs(dx) - 80, 400)))

    def start_focus(self, minutes):
        self.focus_until = time.monotonic() + minutes * 60
        self.state, self.busy, self.away = "idle", False, False
        self.play.emit("idle_front")
        self._say("focus_start", force=True)

    def sleep_now(self):
        self.state, self.busy, self.slept = "sleep", False, 0
        self.play.emit("sleep")
        self._say("sleepy", force=True)

    def _start_walk(self):
        self.state = "walk"
        self.walk.emit(random.choice([-1, 1]), random.randint(150, 600))

    def on_walk_done(self):
        if self.state == "walk":
            self.state = "idle"
            self.bored = max(0, self.bored - 25)
            self.play.emit("idle_front")

    def interrupt(self):
        self.quiet = 0
        if self.state == "walk":
            self.state = "idle"
            self.play.emit("idle_front")

    def grabbed(self):
        self.state, self.busy, self.quiet = "held", False, 0
        self.away = False
        self.play.emit("dragged")
        self._say("grab", p=0.8, cooldown=4)

    def released(self, fall_dist):
        self.quiet = 0
        if fall_dist > 40:
            self.state = "fall"
            self._one_shot("surprised")
            self._say("fall", p=0.8, cooldown=3)
        else:
            self.state, self.busy = "idle", False
            self.play.emit("idle_front")

    def landed(self):
        self.state = "idle"
        if not self.busy:
            self.play.emit("idle_front")

    def click(self):
        now = time.monotonic()
        self.clicks = [t for t in self.clicks if now - t < 3] + [now]
        self.quiet, self.away = 0, False
        self.add_bond(1)
        if self.state == "sleep":
            self.state = "idle"
            self._one_shot("surprised")
            self._say("grumpy", force=True)
            return
        self.state = "idle"
        if len(self.clicks) >= 3:
            self.clicks.clear()
            self.happy = min(100, self.happy + 25)
            self.bored = 0
            self._one_shot("happy_hop")
            n = self.cfg["pets"] = self.cfg.get("pets", 0) + 1
            if n in (10, 50, 100, 500, 1000):
                self.say.emit(f"That's {n} pets! I love you! <3")
                self.t_say = now
            else:
                self._say("pet", force=True)
        else:
            self.happy = min(100, self.happy + 5)
            self.bored = max(0, self.bored - 10)
            self._one_shot(random.choice(["wave", "spin"]))
            self._say("click", p=0.6, cooldown=3)

    def on_finished(self, name):
        self.busy = False
        self.play.emit(LOOP_FOR.get(self.state, "idle_front"))

    def _one_shot(self, name):
        self.busy = True
        self.play.emit(name)