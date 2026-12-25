# What you see while Pilot works: DUME's own blue cursor, brackets around the thing
# he's about to click, and a status bar at the top of the screen.
# pilot.py starts this as a separate program. Clicks go straight through it.
import json
import math
import os
import sys
import threading
import time

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient, QRegion
from PySide6.QtWidgets import QApplication, QWidget

# Our own file, orb_window.py, has the tools for staying in the background
from orb_window import Messages, hide_from_dock, show_on_every_desktop

TRAVEL = 0.34        # seconds the cursor takes to fly to something
LINGER = 2.6         # how long "done" stays on the screen
COLOURS = {"busy": QColor(70, 175, 255), "ready": QColor(70, 175, 255),
           "done": QColor(60, 230, 160), "halt": QColor(255, 180, 60)}
BAR = (470, 44)      # size of the status bar


def faded(colour, strength):
    colour = QColor(colour)
    colour.setAlphaF(max(0.0, min(1.0, strength)))
    return colour


def ease(part):
    part = max(0.0, min(1.0, part))
    return 1 - (1 - part) ** 3


class View(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput |
                            Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setGeometry(QApplication.primaryScreen().virtualGeometry())

        self.state, self.text, self.label, self.number = "busy", "starting", "", 0
        self.began = self.ended = self.changed = time.monotonic()
        self.target = None
        middle = QApplication.primaryScreen().geometry().center()
        self.start = self.spot = self.goal = QPointF(middle)
        self.left_at = 0.0
        self.trail = []
        self.drawn = QRegion()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.timer.start(16)

    def hear(self, message):
        # A message from pilot.py
        now = time.monotonic()
        if message.get("state") == "busy" and self.state != "busy":
            self.began, self.number = now, 0
        self.state = message.get("state", self.state)
        self.text = message.get("text", self.text)[:46]
        self.label = message.get("label", "")[:52]
        self.number = message.get("number", self.number)
        self.changed = now
        if self.state != "busy":
            self.ended = now
        if "target" in message:
            x, y, wide, tall = message["target"]
            corner = QPointF(self.geometry().topLeft())
            self.target = QRectF(x - corner.x(), y - corner.y(), wide, tall)
            self.start, self.goal, self.left_at = QPointF(self.spot), self.target.center(), now
        elif message.get("clear"):
            self.target = None

    def step(self):
        now = time.monotonic()
        if self.state in ("done", "halt") and now - self.ended > LINGER:
            QApplication.quit()

        # Fly along a gentle curve, not a straight line
        part = (now - self.left_at) / TRAVEL
        if part >= 1:
            self.spot = QPointF(self.goal)
        else:
            along = ease(part)
            line = self.goal - self.start
            bend = QPointF(-line.y(), line.x()) * 0.16
            middle = (self.start + self.goal) / 2 + bend
            self.spot = (self.start * (1 - along) ** 2 + middle * 2 * along * (1 - along) + self.goal * along ** 2)
        self.trail = [(t, p) for t, p in self.trail if now - t < 0.30] + [(now, QPointF(self.spot))]

        # Only redraw the parts that changed, to save power
        area = QRegion(self.bar_box().toAlignedRect().adjusted(-4, -4, 4, 4))
        around = QRectF(self.spot.x() - 60, self.spot.y() - 60, 560, 170)
        for _, point in self.trail:
            around = around.united(QRectF(point.x() - 30, point.y() - 30, 60, 60))
        area += QRegion(around.toAlignedRect())
        if self.target:
            area += QRegion(self.target.adjusted(-50, -50, 50, 50).toAlignedRect())
        self.update(area.united(self.drawn))
        self.drawn = area

    def bar_box(self):
        screen = QApplication.screenAt((self.spot + QPointF(self.geometry().topLeft())).toPoint()) or QApplication.primaryScreen()
        room = screen.availableGeometry().translated(-self.geometry().topLeft())
        return QRectF(room.center().x() - BAR[0] / 2, room.top() + 12, *BAR)

    # ---- Drawing ----

    def paintEvent(self, event):
        paint = QPainter(self)
        paint.setRenderHint(QPainter.Antialiasing)
        now, colour = time.monotonic(), COLOURS[self.state]
        self.draw_bar(paint, colour, now)
        if self.state != "ready":
            if self.target:
                self.draw_brackets(paint, colour, now)
            self.draw_trail(paint, colour, now)
            self.draw_cursor(paint, colour, now)
            self.draw_label(paint, colour)
        paint.end()

    def draw_brackets(self, paint, colour, now):
        # Corners that close in on the target as the cursor arrives
        part = ease((now - self.left_at) / TRAVEL)
        gap = 5 + 26 * (1 - part)
        box = self.target.adjusted(-gap, -gap, gap, gap)
        arm = max(8.0, min(20.0, min(box.width(), box.height()) * 0.28))
        paint.fillRect(self.target, faded(colour, 0.16 * part))
        paint.setPen(QPen(faded(colour, 0.35 + 0.6 * part), 2.2, Qt.SolidLine, Qt.SquareCap))
        for x, y, across, down in ((box.left(), box.top(), 1, 1), (box.right(), box.top(), -1, 1),
                                   (box.left(), box.bottom(), 1, -1), (box.right(), box.bottom(), -1, -1)):
            paint.drawPolyline(QPolygonF([QPointF(x + arm * across, y), QPointF(x, y), QPointF(x, y + arm * down)]))

        # A ripple when he clicks
        after = now - self.left_at - TRAVEL
        paint.setBrush(Qt.NoBrush)
        if 0 < after < 0.45 and self.state == "busy":
            paint.setPen(QPen(faded(colour, 0.8 * (1 - after / 0.45)), 2))
            paint.drawEllipse(self.goal, 8 + 70 * after, 8 + 70 * after)

    def draw_trail(self, paint, colour, now):
        for (_, a), (when, b) in zip(self.trail, self.trail[1:]):
            life = 1 - (now - when) / 0.30
            paint.setPen(QPen(faded(colour, 0.55 * life), 1 + 3 * life, Qt.SolidLine, Qt.RoundCap))
            paint.drawLine(a, b)

    def draw_cursor(self, paint, colour, now):
        glow = QRadialGradient(self.spot, 34)
        glow.setColorAt(0, faded(colour, 0.45))
        glow.setColorAt(1, faded(colour, 0))
        paint.setPen(Qt.NoPen)
        paint.setBrush(glow)
        paint.drawEllipse(self.spot, 34, 34)
        paint.setBrush(Qt.NoBrush)

        # A broken ring turns while he's looking and thinking
        if self.state == "busy" and not self.label:
            paint.setPen(QPen(faded(colour, 0.8), 1.8))
            ring = QRectF(self.spot.x() - 17, self.spot.y() - 17, 34, 34)
            for i in range(3):
                paint.drawArc(ring, int((now * 200 + i * 120) * 16) % 5760, 70 * 16)

        x, y = self.spot.x(), self.spot.y()
        dart = QPolygonF([QPointF(x, y), QPointF(x + 22, y + 9), QPointF(x + 12.5, y + 12.5), QPointF(x + 9, y + 22)])
        paint.setPen(QPen(QColor(235, 247, 255), 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        paint.setBrush(faded(colour, 0.95))
        paint.drawPolygon(dart)

    def draw_label(self, paint, colour):
        words = self.label or ("looking" if self.state == "busy" else self.text)
        font = QFont("Menlo", 12)
        number = f"{self.number:02d} " if self.number else ""
        sizes = QFontMetricsF(font)
        box = QRectF(self.spot.x() + 26, self.spot.y() + 24, sizes.horizontalAdvance(number + words) + 24, 26)
        paint.setPen(QPen(faded(colour, 0.35), 1))
        paint.setBrush(QColor(8, 13, 20, 225))
        paint.drawRoundedRect(box, 6, 6)
        paint.fillRect(QRectF(box.left(), box.top() + 5, 3, 16), colour)
        paint.setFont(font)
        paint.setPen(faded(colour, 0.75))
        paint.drawText(box.adjusted(12, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, number)
        paint.setPen(QColor(232, 242, 250))
        paint.drawText(box.adjusted(12 + sizes.horizontalAdvance(number), 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, words)

    def draw_bar(self, paint, colour, now):
        box = self.bar_box()
        shape = QPainterPath()
        shape.addRoundedRect(box, BAR[1] / 2, BAR[1] / 2)
        paint.setPen(QPen(faded(colour, 0.85), 1.4))
        paint.setBrush(QColor(8, 13, 20, 232))
        paint.drawPath(shape)

        # A light that runs along the bottom while he's working
        if self.state == "busy":
            paint.save()
            paint.setClipPath(shape)
            x = box.left() + (now * 0.45 % 1.25 - 0.12) * box.width()
            shine = QRadialGradient(QPointF(x, box.bottom()), 90)
            shine.setColorAt(0, faded(colour, 0.7))
            shine.setColorAt(1, faded(colour, 0))
            paint.fillRect(QRectF(x - 90, box.bottom() - 2.5, 180, 2.5), shine)
            paint.restore()

        # A small turning target on the left
        centre = QPointF(box.left() + 24, box.center().y())
        paint.setBrush(Qt.NoBrush)
        paint.setPen(QPen(colour, 1.8))
        turn = now * 90 if self.state == "busy" else 0
        for i in range(4):
            paint.drawArc(QRectF(centre.x() - 9, centre.y() - 9, 18, 18), int((turn + i * 90 + 15) * 16) % 5760, 60 * 16)
        paint.setBrush(colour)
        paint.drawEllipse(centre, 2.4, 2.4)

        title = QFont("Avenir Next", 13, QFont.DemiBold)
        paint.setFont(title)
        paint.setPen(QColor(240, 247, 252))
        paint.drawText(QRectF(box.left() + 44, box.top(), 60, BAR[1]), Qt.AlignVCenter, "Pilot")
        small = QFont("Menlo", 11)
        paint.setFont(small)
        spent = (now if self.state == "busy" else self.ended) - self.began
        right = "" if self.state == "ready" else f"{spent:.1f}s"
        paint.setPen(QColor(150, 168, 184))
        paint.drawText(QRectF(box.right() - 62, box.top(), 46, BAR[1]), Qt.AlignVCenter | Qt.AlignRight, right)
        paint.drawText(QRectF(box.right() - 134, box.top(), 70, BAR[1]), Qt.AlignVCenter | Qt.AlignRight, "esc esc" if self.state in ("busy",) else "")
        step = f"{self.number:02d} " if self.number and self.state == "busy" else ""
        words = QFontMetricsF(small).elidedText(step + self.text, Qt.ElideRight, BAR[0] - 240)
        paint.setPen(QColor(205, 222, 236))
        paint.drawText(QRectF(box.left() + 98, box.top(), BAR[0] - 235, BAR[1]), Qt.AlignVCenter, words)


if __name__ == "__main__":
    os.environ["QT_MAC_DISABLE_FOREGROUND_APPLICATION_TRANSFORM"] = "1"
    app = QApplication(sys.argv)
    view = View()
    QTimer.singleShot(150, lambda: (hide_from_dock(), view.show(), show_on_every_desktop(view)))
    messages = Messages()
    messages.arrived.connect(view.hear)
    messages.ended.connect(app.quit)
    threading.Thread(target=messages.read, daemon=True).start()
    sys.exit(app.exec())
