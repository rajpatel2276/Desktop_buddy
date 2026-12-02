import json
from pathlib import Path
from PySide6.QtCore import QObject, QTimer, Qt, Signal
from PySide6.QtGui import QPixmap

ONE_SHOT = {"happy_hop", "surprised", "wave", "spin"}

class Animator(QObject):
    frame_changed = Signal(QPixmap)
    finished = Signal(str)

    def __init__(self, sheet_png, sheet_json, scale=3):
        super().__init__()
        meta = json.loads(Path(sheet_json).read_text())
        self.fw, self.fh = meta["frame_size"]
        self.info = meta["animations"]
        sheet = QPixmap(str(sheet_png))
        self.frames = {}
        for name, a in self.info.items():
            row = []
            for i in range(a["frames"]):
                pm = sheet.copy(i * self.fw, a["row"] * self.fh,
                                self.fw, self.fh)
                if scale != 1:
                    pm = pm.scaled(self.fw * scale, self.fh * scale,
                                   Qt.IgnoreAspectRatio, Qt.FastTransformation)
                row.append(pm)
            self.frames[name] = row
        del sheet
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.name = None
        self.index = 0

    def play(self, name):
        self.name, self.index = name, 0
        self.frame_changed.emit(self.frames[name][0])
        self.timer.start(1000 // self.info[name]["fps"])

    def _tick(self):
        frames = self.frames[self.name]
        self.index += 1
        if self.index >= len(frames):
            if self.name in ONE_SHOT:
                self.timer.stop()
                self.finished.emit(self.name)
                return
            self.index = 0
        self.frame_changed.emit(frames[self.index])