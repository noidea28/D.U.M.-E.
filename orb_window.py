# DUME's body: the gold hologram orb that floats on the desktop.
# orb.py starts this as a separate program and sends it messages.
import ctypes
import json
import math
import os
import random
import sys
import threading
import time

import numpy as np
from PySide6.QtCore import QLineF, QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QApplication, QWidget

# Our own file, face.py, which draws his face
from face import Face

SIZE = int(os.environ.get("DUME_ORB_SIZE", 380))   # width and height of the window
FRAMES = 30          # pictures drawn each second
ERROR_SECONDS = 3    # how long the error mood lasts
LOUDNESS_RATE = 30   # loudness numbers for each second of speech
SHARP = 2            # draw at double size, so it looks crisp on a Mac screen
FULL = 0.46 * SIZE   # distance from the middle to the outer edge

# How each mood looks: spin speed, orb size, brightness, how red and how white it is,
# and the words under it. Resting is small and dim, so that listening stands out.
MOODS = {
    "idle":      {"spin": 0.10, "size": 0.74, "light": 0.50, "red": 0.0, "white": 0.0},
    "listening": {"spin": 0.45, "size": 0.88, "light": 1.00, "red": 0.0, "white": 0.38},
    "thinking":  {"spin": 1.50, "size": 0.80, "light": 0.85, "red": 0.0, "white": 0.0},
    "speaking":  {"spin": 0.34, "size": 0.88, "light": 0.95, "red": 0.0, "white": 0.0},
    "pilot":     {"spin": 0.90, "size": 0.88, "light": 1.00, "red": 0.0, "white": 0.0},
    "error":     {"spin": 0.05, "size": 0.72, "light": 0.60, "red": 0.75, "white": 0.0},
}
WORDS = {"listening": "Listening", "thinking": "Thinking", "pilot": "Working", "error": "Something went wrong"}


# DUME is gold and Ultron is red. Pilot mode's blue is made by swapping the red and blue.
RED = False


def set_red(on):
    global RED
    RED = on


def redden(picture):
    # Make a red copy of a gold picture, using the same colours as gold() below
    picture = picture.copy()
    dots = np.frombuffer(picture.bits(), np.uint8).reshape(picture.height(), -1, 4)
    blue, green, strength = (dots[..., i].astype(np.float32) for i in (0, 1, 3))
    dots[..., 0] = np.clip(0.875 * blue + 0.09 * strength, 0, strength)
    dots[..., 1] = np.clip(1.10 * green - 0.337 * strength, 0, strength)
    return picture


def gold(strength, heat):
    # heat goes from 0 (deep orange, or deep red) to 1 (almost white)
    if RED:
        return QColor(255, int(22 + 130 * heat ** 1.5), int(30 + 105 * heat ** 1.6), int(255 * min(1, strength)))
    return QColor(255, int(98 + 118 * heat), int(8 + 120 * heat ** 2), int(255 * min(1, strength)))


def spot(angle, far):
    # A point on a circle, where far = 1 is the outer edge
    return QPointF(math.cos(angle) * far * FULL, math.sin(angle) * far * FULL)


def make_layer(draw):
    # Draw one part of the orb once, and add a glow. Each frame then only has to
    # turn the finished parts, which keeps the orb quick.
    side = SIZE * SHARP
    sharp = QImage(side, side, QImage.Format_ARGB32_Premultiplied)
    sharp.fill(0)
    paint = QPainter(sharp)
    paint.setRenderHint(QPainter.Antialiasing)
    paint.setCompositionMode(QPainter.CompositionMode_Plus)
    paint.translate(side / 2, side / 2)
    paint.scale(SHARP, SHARP)
    draw(paint, random.Random(draw.__name__))
    paint.end()

    # Shrinking and stretching a copy blurs it, which makes the glow
    layer = QImage(sharp)
    paint = QPainter(layer)
    paint.setRenderHint(QPainter.SmoothPixmapTransform)
    paint.setCompositionMode(QPainter.CompositionMode_Plus)
    for shrink, strength in ((6, 0.75), (16, 0.6)):
        small = sharp.scaled(side // shrink, side // shrink, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        paint.setOpacity(strength)
        paint.drawImage(QRectF(0, 0, side, side), small)
    paint.end()
    return layer


def dash(paint, pick, angle, far, length, wide=1.0, strength=0.7):
    # One short glowing stroke that follows the circle
    heat = pick.random() ** 1.6
    paint.setPen(QPen(gold(strength * pick.uniform(0.35, 1), heat), wide * pick.uniform(0.6, 1.3)))
    turn = length / max(far, 0.05)
    paint.drawLine(spot(angle, far), spot(angle + turn, far + pick.uniform(-0.008, 0.008)))


def draw_band(paint, pick):
    # The thick ring of sparks, brighter in some places than others
    for _ in range(1500):
        angle = pick.uniform(0, math.tau)
        thick = 0.022 + 0.03 * (1 + math.sin(angle * 2 + 1)) / 2
        far = 0.70 + pick.gauss(0, thick)
        glow = 0.45 + 0.4 * math.sin(angle * 3 + 0.6) * math.sin(angle + 2)
        dash(paint, pick, angle, far, pick.uniform(0.008, 0.05), 1.0, glow)
    # Hot sparks on top
    for _ in range(150):
        dash(paint, pick, pick.uniform(0, math.tau), 0.70 + pick.gauss(0, 0.035), pick.uniform(0.01, 0.04), 1.8, 1.1)


def draw_shaky(paint, pick):
    # Thin shaky lines just inside the thick ring
    for base, strength in ((0.62, 0.75), (0.645, 0.45), (0.60, 0.35)):
        path, shake = QPainterPath(), 0
        start, length = pick.uniform(0, 6), pick.uniform(3.6, 5.4)
        for i in range(260):
            shake = shake * 0.8 + pick.gauss(0, 0.006)
            point = spot(start + length * i / 259, base + shake)
            path.lineTo(point) if i else path.moveTo(point)
        paint.setPen(QPen(gold(strength, 0.45), 1.1))
        paint.drawPath(path)
    # Little blocks, like circuits
    for _ in range(170):
        dash(paint, pick, pick.uniform(0, math.tau), pick.uniform(0.50, 0.64), pick.uniform(0.01, 0.05), 1.0, 0.5)


def draw_shell(paint, pick):
    # The outer shell: part of a wheel, with beads and spokes
    for far, start, length in ((0.95, 1.75, 2.35), (0.86, 1.6, 2.7), (0.93, 4.35, 0.55), (0.90, 5.6, 0.5)):
        steps = int(length * 60)
        for i in range(steps):
            if pick.random() < 0.86:
                dash(paint, pick, start + length * i / steps, far, 0.016, 1.2, 0.75)
    angle = 1.8
    while angle < 4.1:
        inner, outer = pick.uniform(0.72, 0.80), pick.uniform(0.86, 0.96)
        for side in (0, pick.uniform(0.012, 0.03)):
            paint.setPen(QPen(gold(pick.uniform(0.35, 0.8), pick.uniform(0.2, 0.6)), 1.1))
            paint.drawLine(spot(angle + side, inner), spot(angle + side, outer))
        paint.setPen(QPen(gold(1, 0.85), 2.2, Qt.SolidLine, Qt.RoundCap))
        paint.drawPoint(spot(angle, outer))
        angle += pick.uniform(0.05, 0.17)
    # Bunches of strokes that stick out past the edge
    for middle, spread, reach in ((1.86, 0.10, 1.0), (4.66, 0.15, 0.99), (3.9, 0.08, 0.97), (0.05, 0.22, 0.95)):
        for _ in range(26):
            angle, far = pick.gauss(middle, spread), pick.uniform(0.72, 0.88)
            paint.setPen(QPen(gold(pick.uniform(0.2, 0.75), pick.uniform(0.1, 0.8)), pick.uniform(0.7, 1.5)))
            paint.drawLine(spot(angle, far), spot(angle, min(reach, far + pick.uniform(0.03, 0.16))))


def draw_scan(paint, pick):
    # Flat scan lines across the inside
    for _ in range(760):
        y = pick.uniform(-0.62, 0.62)
        edge = math.sqrt(0.64 ** 2 - y * y)
        x, length = pick.uniform(-edge, edge), pick.uniform(0.02, 0.16) * pick.random()
        paint.setPen(QPen(gold(pick.uniform(0.08, 0.5), pick.random() ** 2), pick.uniform(0.6, 1.2)))
        paint.drawLine(QPointF(x * FULL, y * FULL), QPointF(min(edge, x + length) * FULL, y * FULL))
    # Blocks of fine lines, like pages of code
    for _ in range(26):
        x, y, wide = pick.uniform(-0.5, 0.35), pick.uniform(-0.5, 0.45), pick.uniform(0.06, 0.18)
        for row in range(pick.randrange(5, 14)):
            end = x + wide * pick.uniform(0.5, 1)
            if math.hypot(x, y + row * 0.014) < 0.62 and math.hypot(end, y + row * 0.014) < 0.62:
                paint.setPen(QPen(gold(pick.uniform(0.12, 0.38), 0.2), 0.8))
                paint.drawLine(QPointF(x * FULL, (y + row * 0.014) * FULL), QPointF(end * FULL, (y + row * 0.014) * FULL))
    # Clouds of bright flecks
    for _ in range(9):
        angle, far, lean = pick.uniform(0, math.tau), pick.uniform(0.28, 0.52), pick.uniform(-0.6, 0.6)
        for _ in range(26):
            point = spot(angle + pick.gauss(0, 0.16), far + pick.gauss(0, 0.04))
            step = QPointF(math.cos(lean), math.sin(lean)) * pick.uniform(2, 8)
            paint.setPen(QPen(gold(pick.uniform(0.2, 0.8), pick.random()), pick.uniform(0.7, 1.4)))
            paint.drawLine(point, point + step)
    # A brighter beam through the eye
    for _ in range(60):
        x, y = pick.uniform(-0.45, 0.62), pick.gauss(0.03, 0.018)
        paint.setPen(QPen(gold(pick.uniform(0.2, 0.7), pick.uniform(0.2, 0.7)), 1))
        paint.drawLine(QPointF(x * FULL, y * FULL), QPointF((x + pick.uniform(0.04, 0.2)) * FULL, y * FULL))


def draw_sweep(paint, pick):
    # Big smooth curves, each made from many fine lines
    for x, y, wide, tall, start, length, count in (
            (0.02, 0.02, 0.42, 0.56, 100, 165, 16), (0.06, -0.05, 0.34, 0.36, 20, 150, 14),
            (-0.10, -0.16, 0.44, 0.74, 95, 80, 12), (0.05, 0.0, 0.52, 0.46, -60, 95, 8)):
        for i in range(count):
            grow = 1 + (i - count / 2) * 0.007
            box = QRectF((x - wide * grow) * FULL, (y - tall * grow) * FULL, 2 * wide * grow * FULL, 2 * tall * grow * FULL)
            paint.setPen(QPen(gold(pick.uniform(0.10, 0.42), pick.uniform(0.1, 0.5)), pick.uniform(0.6, 1.4)))
            paint.drawArc(box, int((start + pick.uniform(-9, 9)) * 16), int((length + pick.uniform(-14, 14)) * 16))


def draw_eye(paint, pick):
    # The bright eye in the middle, with a swirl around it
    glow = QRadialGradient(QPointF(0, 0), 0.30 * FULL)
    glow.setColorAt(0, gold(0.34, 0.4))
    glow.setColorAt(0.4, gold(0.18, 0.2))
    glow.setColorAt(1, gold(0, 0))
    paint.setPen(Qt.NoPen)
    paint.setBrush(glow)
    paint.drawEllipse(QPointF(0, 0), 0.30 * FULL, 0.30 * FULL)
    paint.setBrush(Qt.NoBrush)
    for _ in range(26):
        far = pick.choice((0.055, 0.09, 0.115)) + pick.gauss(0, 0.005)
        box = QRectF(-far * FULL, -far * FULL, 2 * far * FULL, 2 * far * FULL)
        paint.setPen(QPen(gold(pick.uniform(0.2, 0.5), pick.uniform(0.4, 1)), pick.uniform(0.6, 1.3)))
        paint.drawArc(box, pick.randrange(5760), pick.randrange(900, 3600))
    for _ in range(46):
        # Strokes that spiral out from the eye
        start, path = pick.gauss(3.5, 0.45), QPainterPath()
        far, grow = pick.uniform(0.11, 0.17), pick.uniform(0.02, 0.10)
        for i in range(16):
            point = spot(start + i * 0.09, far + grow * i / 15)
            path.lineTo(point) if i else path.moveTo(point)
        paint.setPen(QPen(gold(pick.uniform(0.06, 0.28), pick.uniform(0.2, 0.8)), pick.uniform(0.7, 1.8)))
        paint.drawPath(path)


class Messages(QObject):
    # Carries messages from the reading thread to the window
    arrived = Signal(dict)
    ended = Signal()

    def read(self):
        for line in sys.stdin:
            try:
                self.arrived.emit(json.loads(line))
            except ValueError:
                pass  # skip a message that makes no sense
        self.ended.emit()


class Orb(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.floating = parent is None  # False inside the full-screen display
        self.look = "orb"               # or "face"
        self.face = Face()
        # No frame, always on top, see-through, and never takes over the keyboard
        self.resize(SIZE, SIZE)
        if self.floating:
            self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                                Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
            self.setAttribute(Qt.WA_TranslucentBackground)
            self.setAttribute(Qt.WA_ShowWithoutActivating)

            # Start in the bottom-right corner
            screen = QApplication.primaryScreen().availableGeometry()
            self.move(screen.right() - SIZE - 20, screen.bottom() - SIZE - 20)

        # Each part of the orb: its picture, spin speed, how far it tips,
        # and how much it grows when George speaks
        self.layers = [
            (make_layer(draw_scan), 0.0, 0.00, 0.04),
            (make_layer(draw_shell), 0.5, 0.16, 0.12),
            (make_layer(draw_shaky), -1.3, 0.12, 0.09),
            (make_layer(draw_band), 0.8, 0.08, 0.07),
            (make_layer(draw_sweep), -0.7, 0.30, 0.05),
            (make_layer(draw_eye), 2.2, 0.10, 0.45),
        ]
        self.red_layers = [(redden(picture), *rest) for picture, *rest in self.layers]
        self.canvas = QImage(SIZE * SHARP, SIZE * SHARP, QImage.Format_ARGB32_Premultiplied)

        self.blue = False         # True while Pilot mode is on
        self.hint = ""            # what to say to wake him up
        self.hearing = 0.0
        self.mood = "idle"
        self.since = time.monotonic()
        self.now = {**MOODS["idle"]}
        self.angle = 0.0
        self.level = 0.0
        self.loudness = []

        # Twice a second, check which screen you're using
        self.away = 0
        self.follower = QTimer(self)
        self.follower.timeout.connect(self.follow)
        if self.floating:
            self.follower.start(500)

        self.last = time.monotonic()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.timer.start(1000 // FRAMES)

    def set_mood(self, message):
        # The full-screen display takes over while it's open
        if "hidden" in message and self.floating:
            self.setVisible(not message["hidden"])
        self.look = message.get("look", self.look)
        if "who" in message:
            set_red(message["who"] == "ultron")
            self.face.stern = RED

        # Change mood, and keep the loudness of the voice if there is one
        if message.get("mood") in MOODS and not (message["mood"] == self.mood == "listening"):
            self.mood = message["mood"]
            self.since = time.monotonic()
            self.loudness = message.get("loudness", [])
        self.blue = message.get("blue", self.blue)
        self.hint = message.get("hint", self.hint)

        # How loud you are right now, so the orb moves with your voice too
        self.hearing = message.get("hearing", 0.0)

    def follow(self):
        # If your mouse has been on another screen for a second, move there too,
        # to the same spot (for example, the bottom-right corner)
        here = QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()
        there = QApplication.screenAt(QCursor.pos())
        self.away = self.away + 1 if there and there != here else 0
        if self.away >= 2:
            old, new = here.availableGeometry(), there.availableGeometry()
            across = (self.x() - old.x()) / max(1, old.width() - SIZE)
            down = (self.y() - old.y()) / max(1, old.height() - SIZE)
            self.move(new.x() + int(max(0, min(1, across)) * (new.width() - SIZE)),
                      new.y() + int(max(0, min(1, down)) * (new.height() - SIZE)))
            self.away = 0

    def step(self):
        now = time.monotonic()
        passed = min(now - self.last, 0.1)
        self.last = now

        if self.mood == "error" and now - self.since > ERROR_SECONDS:
            self.mood = "idle"

        # Draw fewer pictures while resting, to save battery
        self.timer.setInterval(1000 // (20 if self.mood == "idle" else FRAMES))

        # Glide towards the new mood instead of jumping
        goal = MOODS[self.mood]
        glide = 1 - math.exp(-passed * 5)
        for key in goal:
            self.now[key] += (goal[key] - self.now[key]) * glide
        self.angle += self.now["spin"] * passed

        # Follow how loud George is at this moment
        spot = int((now - self.since) * LOUDNESS_RATE)
        loud = self.loudness[spot] if self.mood in ("speaking", "pilot") and spot < len(self.loudness) else 0
        if self.mood == "listening":
            loud = self.hearing
        self.level += (loud - self.level) * (1 - math.exp(-passed * 18))
        self.update()

    def paintEvent(self, event):
        now = time.monotonic()
        light = self.now["light"] + self.level * 0.35
        if not self.floating:
            light = max(light, 0.85)  # the full-screen one always shines
        side = SIZE * SHARP

        # Put the parts together on a hidden canvas first
        self.canvas.fill(0)
        paint = QPainter(self.canvas)
        paint.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        paint.setCompositionMode(QPainter.CompositionMode_Plus)
        if self.look == "face":
            self.draw_face(paint, now, light)
        for number, (picture, speed, tip, grow) in enumerate([] if self.look == "face" else self.red_layers if RED else self.layers):
            paint.save()
            paint.translate(side / 2, side / 2)
            size = self.now["size"] * (1 + self.level * grow)
            paint.scale(size, size)

            # Squashing a circle in a direction that slowly turns makes it look 3D
            lean = self.angle * 0.6 + number * 1.3
            paint.rotate(math.degrees(lean))
            paint.scale(1 - tip * (0.5 + 0.5 * math.sin(self.angle * 0.9 + number * 2)), 1)
            paint.rotate(math.degrees(self.angle * speed - lean))

            # A tiny flicker, like a real hologram
            flicker = 0.93 + 0.07 * math.sin(now * (9 + number * 3.7)) * math.sin(now * 4.3 + number)
            paint.setOpacity(max(0, min(1, light * flicker)))
            paint.drawImage(QPointF(-side / 2, -side / 2), picture)
            paint.restore()

        # Bars around the ring that jump with George's voice
        if self.level > 0.02 and self.look == "orb":
            paint.translate(side / 2, side / 2)
            paint.scale(SHARP * self.now["size"], SHARP * self.now["size"])
            lines = []
            for i in range(150):
                angle = i * math.tau / 150
                jump = abs(math.sin(i * 1.7 + now * 13) * math.sin(i * 0.31 - now * 6))
                lines.append(QLineF(spot(angle, 0.76), spot(angle, 0.76 + 0.22 * jump * self.level)))
            paint.setOpacity(1)
            paint.setPen(QPen(gold(0.75, 0.5), 1.5))
            paint.drawLines(lines)
            paint.resetTransform()

        # Make it glow almost white while he listens
        if self.now["white"] > 0.01:
            paint.setOpacity(1)
            paint.setCompositionMode(QPainter.CompositionMode_SourceAtop)
            paint.fillRect(self.canvas.rect(), QColor(255, 244, 214, int(255 * self.now["white"])))
            paint.setCompositionMode(QPainter.CompositionMode_Plus)

        # Turn it blue while Pilot mode is on, by swapping the red and blue in the picture
        if self.blue:
            paint.end()
            self.canvas = self.canvas.rgbSwapped()
            if RED:
                # Red would turn purple, so add some green to make a clean blue
                dots = np.frombuffer(self.canvas.bits(), np.uint8).reshape(side, -1, 4)
                np.maximum(dots[..., 1], (dots[..., 0] * 0.62).astype(np.uint8), out=dots[..., 1])
            paint = QPainter(self.canvas)

        # Turn it red when something goes wrong
        if self.now["red"] > 0.01:
            paint.setOpacity(1)
            paint.setCompositionMode(QPainter.CompositionMode_SourceAtop)
            paint.fillRect(self.canvas.rect(), QColor(215, 40, 15, int(255 * self.now["red"])))
        paint.end()

        # Now put it on the screen
        paint = QPainter(self)
        paint.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        if self.mood == "error":
            # Flicker, and droop a little
            paint.setOpacity(0.5 + 0.5 * abs(math.sin(now * 23) * math.sin(now * 7)))
            paint.translate(0, 16 * min(1, (now - self.since) * 2))

        paint.drawImage(QRectF(0, 0, SIZE, SIZE), self.canvas)
        paint.setOpacity(1)
        paint.resetTransform()
        colour = QColor(110, 190, 255) if self.blue else QColor(255, 88, 76) if RED else QColor(255, 190, 95)
        if self.mood == "listening":
            self.draw_pulses(paint, now, colour)
        if self.floating:
            self.draw_words(paint, colour)
        paint.end()

    def draw_face(self, paint, now, light):
        # The outer ring turns behind him, so he still looks like DUME
        side = SIZE * SHARP
        paint.save()
        paint.translate(side / 2, side / 2)
        paint.rotate(math.degrees(self.angle * 0.5))
        paint.setOpacity(0.34 * light)
        paint.drawImage(QPointF(-side / 2, -side / 2), (self.red_layers if RED else self.layers)[1][0])
        paint.restore()
        paint.setOpacity(1)
        paint.scale(SHARP, SHARP)
        mouth = self.level if self.mood in ("speaking", "pilot") else 0
        self.face.draw(paint, QPointF(SIZE / 2, SIZE * 0.45), SIZE * 0.335 * (0.86 + 0.14 * self.now["size"]),
                       now, min(1.0, 0.25 + light * 0.8), min(1.0, mouth * 1.15), gold)
        paint.resetTransform()

    def draw_pulses(self, paint, now, colour):
        # Rings that close in on him, as if he's drawing your voice in
        for i in range(3):
            part = (now * 0.75 + i / 3) % 1
            far = FULL * (1.05 - 0.38 * part)
            ring = QColor(colour)
            ring.setAlphaF(0.85 * math.sin(math.pi * part))
            paint.setPen(QPen(ring, 2 + 5 * self.level))
            paint.setBrush(Qt.NoBrush)
            paint.drawEllipse(QPointF(SIZE / 2, SIZE / 2), far, far)

    def draw_words(self, paint, colour):
        # A small label under the orb, so there's never any doubt
        text = WORDS.get(self.mood, "")
        if self.mood == "idle":
            text = ("Pilot mode" if self.blue else "") + (" \u00b7 " if self.blue and self.hint else "") + self.hint
        if not text:
            return
        bright = self.mood != "idle"
        font = QFont("Avenir Next", 14 if bright else 12, QFont.DemiBold if bright else QFont.Medium)
        wide = QFontMetricsF(font).horizontalAdvance(text) + (46 if self.mood == "listening" else 28)
        box = QRectF((SIZE - wide) / 2, SIZE - 32, wide, 27)
        edge = QColor(colour)
        edge.setAlphaF(0.95 if bright else 0.35)
        paint.setPen(QPen(edge, 1.4))
        paint.setBrush(QColor(12, 13, 18, 225 if bright else 165))
        paint.drawRoundedRect(box, 13.5, 13.5)
        if self.mood == "listening":
            # A dot that grows as you speak
            paint.setPen(Qt.NoPen)
            paint.setBrush(QColor(255, 85, 75))
            paint.drawEllipse(QPointF(box.left() + 17, box.center().y()), 4 + 3 * self.level, 4 + 3 * self.level)
            box = box.adjusted(18, 0, 0, 0)
        paint.setFont(font)
        paint.setPen(QColor(255, 255, 255, 245 if bright else 170))
        paint.drawText(box, Qt.AlignCenter, text)

    def mousePressEvent(self, event):
        # Drag the orb anywhere on the screen
        if self.floating:
            self.windowHandle().startSystemMove()


def mac_tools():
    # Lets Python talk to macOS directly, for things Qt can't do
    objc = ctypes.cdll.LoadLibrary("/usr/lib/libobjc.dylib")
    objc.objc_getClass.restype = objc.sel_registerName.restype = ctypes.c_void_p
    objc.objc_getClass.argtypes = objc.sel_registerName.argtypes = [ctypes.c_char_p]
    address = ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value
    get = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(address)
    put = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long)(address)
    return objc, get, put


def hide_from_dock():
    # Ask macOS to treat the orb as a helper: no Dock icon, no keyboard
    objc, get, put = mac_tools()
    mac_app = get(objc.objc_getClass(b"NSApplication"), objc.sel_registerName(b"sharedApplication"))
    put(mac_app, objc.sel_registerName(b"setActivationPolicy:"), 1)


def show_on_every_desktop(widget):
    # Keep the orb in view when you swipe to another desktop or a full-screen app.
    # The numbers mean: join all desktops (1), stay still (16), allow full screen (256)
    objc, get, put = mac_tools()
    mac_window = get(int(widget.winId()), objc.sel_registerName(b"window"))
    put(mac_window, objc.sel_registerName(b"setCollectionBehavior:"), 1 + 16 + 256)


if __name__ == "__main__":
    # Open quietly in the background, so the orb never takes over the keyboard
    os.environ["QT_MAC_DISABLE_FOREGROUND_APPLICATION_TRANSFORM"] = "1"
    app = QApplication(sys.argv)
    orb = Orb()

    # Wait a moment for macOS to settle, then show the orb
    QTimer.singleShot(300, lambda: (hide_from_dock(), orb.show(), show_on_every_desktop(orb)))

    # Listen for messages, and close when DUME closes
    messages = Messages()
    messages.arrived.connect(orb.set_mood)
    messages.ended.connect(app.quit)
    threading.Thread(target=messages.read, daemon=True).start()
    sys.exit(app.exec())
