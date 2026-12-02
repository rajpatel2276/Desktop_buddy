from PySide6.QtCore import Qt, QTimer, QRectF, QPointF
from PySide6.QtGui import (QPainter, QColor, QFont, QPen, QPolygonF,
                           QFontMetrics)
from PySide6.QtWidgets import QWidget

INK = QColor(50, 40, 60)

class Bubble(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                            | Qt.Tool | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._font = QFont("Segoe UI", 10, QFont.Bold)
        self._text = ""
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def say(self, text):
        self._text = text
        r = QFontMetrics(self._font).boundingRect(0, 0, 200, 400,
                                                  Qt.TextWordWrap, text)
        self.resize(r.width() + 28, r.height() + 28)
        self.show()
        self.update()
        self._timer.start(2500 + 60 * len(text))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        body = QRectF(1, 1, self.width() - 2, self.height() - 10)
        p.setPen(QPen(INK, 2))
        p.setBrush(QColor(255, 255, 255, 245))
        p.drawRoundedRect(body, 10, 10)
        cx, b = self.width() / 2, body.bottom()
        tail = [QPointF(cx - 6, b - 1), QPointF(cx, b + 7), QPointF(cx + 6, b - 1)]
        p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF(tail))
        p.setPen(QPen(INK, 2))
        p.drawLine(tail[0], tail[1])
        p.drawLine(tail[1], tail[2])
        p.setFont(self._font)
        p.drawText(body.adjusted(10, 6, -10, -6),
                   Qt.AlignCenter | Qt.TextWordWrap, self._text)