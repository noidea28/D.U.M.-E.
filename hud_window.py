# DUME's full-screen display. The layout is inspired by OpenUltron's; the drawing is his own.
# orb.py starts this as a separate program and sends it messages. Press Esc to close it.
import ctypes
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime

os.environ["DUME_ORB_SIZE"] = "560"          # this must come before orb_window is loaded

import numpy as np
from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
                           QPolygonF, QRadialGradient, QTextLayout, QTextOption)
from PySide6.QtWidgets import QApplication, QLineEdit, QWidget

# Our own files: face.py draws his face, and orb_window.py draws the hologram
from face import line_of
import orb_window
from orb_window import SIZE, Messages, Orb, gold, mac_tools

RED = QColor(255, 52, 48)       # Ultron
GOLD = QColor(255, 168, 62)     # DUME
BLUE = QColor(84, 164, 255)
SPARK = QColor(255, 196, 70)    # the glowing threads
PAPER = QColor(255, 240, 236)
STATES = {"idle": "STANDBY", "listening": "LISTENING", "thinking": "THINKING", "speaking": "SPEAKING",
          "pilot": "WORKING", "error": "TRY AGAIN"}


def see(colour, strength):
    colour = QColor(colour)
    colour.setAlphaF(max(0.0, min(1.0, strength)))
    return colour


def code_font(size, bold=False, gap=0.0):
    font = QFont("Menlo", size, QFont.Bold if bold else QFont.Normal)
    font.setLetterSpacing(QFont.AbsoluteSpacing, gap)
    return font


def ask(*command):
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


class Facts(QObject):
    # Measures the Mac in the background, so the display never freezes. All of it is real.
    found = Signal(dict)

    def run(self):
        total = int(ask("sysctl", "-n", "hw.memsize") or 0) / 2 ** 30
        self.found.emit({"chip": ask("sysctl", "-n", "machdep.cpu.brand_string").strip(), "ram_total": total})
        cores, weather_at = os.cpu_count() or 1, 0
        while True:
            facts = {"cpu": min(100, round(sum(float(n) for n in ask("ps", "-A", "-o", "%cpu=").split()) / cores))}
            free = re.search(r"percentage: (\d+)%", ask("memory_pressure", "-Q"))
            if free:
                facts["ram_free"] = int(free[1])
            power = ask("pmset", "-g", "batt")
            level = re.search(r"(\d+)%", power)
            if level:
                facts["battery"], facts["charging"] = int(level[1]), "AC Power" in power
            graphics = re.search(r'"Device Utilization %"=(\d+)', ask("ioreg", "-r", "-d", "1", "-c", "IOAccelerator"))
            if graphics:
                facts["gpu"] = int(graphics[1])
            disk = shutil.disk_usage("/")
            facts["disk_free"] = round(100 * disk.free / disk.total)
            if time.time() - weather_at > 1200:
                weather_at = time.time()
                facts["weather"] = self.get_weather()
            self.found.emit(facts)
            time.sleep(2.5)

    @staticmethod
    def get_weather():
        # Only if you've told DUME your town
        try:
            from daily import get_home, get_weather
            text = get_weather("home", "today") if get_home() else ""
        except (OSError, ValueError, KeyError):
            return None
        now = re.search(r"Right now it is (-?\d+) degrees and ([\w ]+)\.", text)
        return f"{now[1]}\u00b0 {now[2]}" if now else None


# ---- The landscape behind his face ----

def draw_landscape(wide, tall, sharp, colour):
    # Glowing wire mountains, drawn once and kept
    picture = QImage(int(wide * sharp), int(tall * sharp), QImage.Format_ARGB32_Premultiplied)
    picture.fill(0)
    paint = QPainter(picture)
    paint.setRenderHint(QPainter.Antialiasing)
    paint.scale(sharp, sharp)
    sky = QLinearGradient(0, 0, 0, tall)
    sky.setColorAt(0, see(colour, 0.10))
    sky.setColorAt(0.55, see(colour, 0.24))
    sky.setColorAt(1, see(colour, 0.10))
    paint.fillRect(QRectF(0, 0, wide, tall), sky)
    paint.setCompositionMode(QPainter.CompositionMode_Plus)

    pick = np.random.default_rng(11)
    rows, points = 36, 420
    across = np.linspace(-0.06, 1.06, points)
    ridges = np.zeros((rows, points))
    for wave, height in ((2.1, 1.0), (4.7, 0.62), (9.5, 0.36), (21, 0.30), (47, 0.24), (95, 0.17), (170, 0.10)):
        phase, slope = pick.uniform(0, 6.28), pick.uniform(-1.6, 1.6)
        for row in range(rows):
            ridges[row] += height * (1 - np.abs(np.sin(across * wave + phase + slope * row / rows * 1.7)))
    ridges = (ridges - ridges.min()) / np.ptp(ridges)
    valley = 0.34 + 0.66 * np.clip(np.abs(across - 0.5) * 2.5, 0, 1)        # lower behind his head
    ys = np.zeros_like(ridges)
    for row in range(rows):
        depth = row / (rows - 1)                                                   # 0 is far away
        base = tall * (0.64 + 0.42 * depth ** 1.5)
        ys[row] = base - ridges[row] ** 1.5 * valley * tall * 0.60 * (1 - 0.70 * depth) * (1 + pick.normal(0, 0.05, points))
        paint.setPen(QPen(see(colour, 0.36 * (1 - depth) ** 0.8 + 0.06), 1))
        paint.drawPolyline(line_of(across * wide, ys[row]))
    for column in range(0, points, 2):
        paint.setPen(QPen(see(colour, 0.13), 1))
        paint.drawPolyline(line_of(np.full(rows, across[column] * wide) + pick.normal(0, 2.0, rows), ys[:, column]))
    peaks = np.sort(ys[0])[points // 5]
    for column in range(points):
        if ys[0, column] < peaks:
            paint.setPen(QPen(see(QColor(255, 210, 200), 0.5), 1.6))
            paint.drawPoint(QPointF(across[column] * wide, ys[0, column]))
    paint.end()
    return glow(picture, wide, tall)


def glow(picture, wide, tall):
    # Shrinking and stretching a copy blurs it, which makes it shine
    small = picture.scaled(picture.width() // 10, picture.height() // 10, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    paint = QPainter(picture)
    paint.setRenderHint(QPainter.SmoothPixmapTransform)
    paint.setCompositionMode(QPainter.CompositionMode_Plus)
    paint.setOpacity(0.55)
    paint.drawImage(QRectF(0, 0, picture.width(), picture.height()), small)
    paint.end()
    return QPixmap.fromImage(picture)


def grow_threads(wide, tall):
    # Golden threads that climb the mountains, like lightning that never fades
    pick, threads = random.Random(5), []
    for start in (0.03, 0.10, 0.22, 0.29, 0.38, 0.63, 0.72, 0.80, 0.91, 0.97):
        x, y, thread = start * wide, tall * pick.uniform(0.86, 1.0), []
        lean = pick.uniform(-0.5, 0.5) + (0.5 if start < 0.5 else -0.5) * 0.5
        for _ in range(pick.randint(12, 22)):
            thread.append(QPointF(x, y))
            x += (lean + pick.uniform(-0.9, 0.9)) * wide * 0.011
            y -= pick.uniform(0.012, 0.031) * tall
        threads.append(thread)
    return threads


class Hud(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setGeometry(QApplication.primaryScreen().geometry())
        self.setMouseTracking(True)
        self.chat, self.hint, self.speed, self.since = [], "", None, time.time()
        self.facts = {}
        self.cpu_story = []                   # the last minute or so, for the graph
        self.shut = set()                     # panels you've folded away
        self.buttons = {}                     # where each button is, filled in as they're drawn
        self.over = None                      # the button under your mouse
        self.pictures = {}
        pick = random.Random(3)
        self.dust = [(pick.random(), pick.random(), pick.uniform(0.6, 2.4), pick.uniform(0.004, 0.02), pick.random() < 0.3)
                     for _ in range(90)]

        self.orb = Orb(self)
        self.orb.timer.stop()                 # step() below moves it instead
        self.typing = QLineEdit(self)
        self.typing.setPlaceholderText("Type a command...")
        self.typing.setFont(QFont("Avenir Next", 17))
        self.typing.returnPressed.connect(self.send)
        self.typing.setFocus()
        self.arrange()

        self.finder = Facts()
        self.finder.found.connect(self.hear_facts)
        threading.Thread(target=self.finder.run, daemon=True).start()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.timer.start(42)

    def step(self):
        # Move the orb and the display together, so everything is only drawn once.
        # Draw fewer pictures while he's resting, to save battery.
        self.timer.setInterval(66 if self.orb.mood == "idle" else 42)
        self.orb.step()
        self.update()

    def arrange(self):
        wide, tall = self.width(), self.height()
        self.bar = QRectF(wide / 2 - 520, tall - 122, 1040, 84)
        self.typing.setGeometry(int(self.bar.left()) + 100, int(self.bar.top()) + 14, int(self.bar.width()) - 200, 56)
        self.orb.move((wide - SIZE) // 2, int(tall * 0.425) - SIZE // 2)
        self.colour_box()

    @property
    def colour(self):
        return BLUE if self.orb.blue else RED if orb_window.RED else GOLD

    def colour_box(self):
        c = self.colour
        self.typing.setStyleSheet(f"QLineEdit {{ background: transparent; color: #fff0ec; border: none; "
                                  f"selection-background-color: rgb({c.red()},{c.green()},{c.blue()}); }}")

    # ---- Messages from DUME ----

    def hear(self, message):
        if message.get("said"):
            who, text = message["said"]
            self.chat = (self.chat + [(who, text)])[-30:]
        before = self.colour
        self.orb.set_mood(message)
        self.orb.setVisible(self.orb.look == "orb")
        self.hint = message.get("hint", self.hint)
        self.speed = message.get("speed", self.speed)
        self.since = message.get("since", self.since)
        if self.colour != before:
            self.colour_box()

    def hear_facts(self, facts):
        self.facts.update({key: value for key, value in facts.items() if value is not None})
        if "cpu" in facts:
            self.cpu_story = (self.cpu_story + [facts["cpu"]])[-40:]

    # ---- Your clicks and typing ----

    def say(self, **message):
        print(json.dumps(message), flush=True)

    def send(self):
        text = self.typing.text().strip()
        self.typing.clear()
        if text:
            self.say(typed=text)

    def close_down(self):
        self.say(closed=True)
        QApplication.quit()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close_down()

    def button_at(self, spot):
        return next((name for name, box in self.buttons.items() if box.contains(spot)), None)

    def mouseMoveEvent(self, event):
        self.over = self.button_at(event.position())
        self.setCursor(Qt.PointingHandCursor if self.over else Qt.ArrowCursor)

    def mousePressEvent(self, event):
        name = self.button_at(event.position())
        if name == "close":
            self.close_down()
        elif name == "face":
            self.say(typed="back to the orb" if self.orb.look == "face" else "show me your face")
        elif name == "brain":
            self.say(typed="show me your brain")
        elif name == "look":
            self.say(typed="what am I holding?")
        elif name == "talk":
            self.say(talk=True)
        elif name == "send":
            self.send()
        elif name and name.startswith("fold "):
            self.shut ^= {name[5:]}
        self.typing.setFocus()

    # ---- Drawing ----

    def paintEvent(self, event):
        paint = QPainter(self)
        paint.setRenderHint(QPainter.Antialiasing)
        wide, tall, c, now = self.width(), self.height(), self.colour, time.monotonic()
        self.buttons = {}
        paint.fillRect(self.rect(), QColor(5, 3, 5))
        if self.orb.look == "face":
            self.draw_face_scene(paint, wide, tall, c, now)
        else:
            self.draw_orb_scene(paint, wide, tall, c, now)
        self.draw_header(paint, wide, c)
        self.draw_transcript(paint, c)
        self.draw_system(paint, wide, c)
        self.draw_state(paint, wide, tall, c)
        self.draw_bar(paint, c)
        paint.end()

    def draw_orb_scene(self, paint, wide, tall, c, now):
        middle = QPointF(wide / 2, tall * 0.425)
        shine = QRadialGradient(middle, wide * 0.42)
        for stop, strength in ((0, 0.30 + 0.12 * self.orb.level), (0.4, 0.11), (1, 0)):
            shine.setColorAt(stop, see(c, strength))
        paint.fillRect(self.rect(), shine)
        paint.setPen(QPen(see(c, 0.045), 1))
        for x in range(int(wide / 2) % 74, wide, 74):
            paint.drawLine(QPointF(x, 0), QPointF(x, tall))
        for y in range(int(middle.y()) % 74, tall, 74):
            paint.drawLine(QPointF(0, y), QPointF(wide, y))

        # Target rings that turn slowly around him
        paint.setBrush(Qt.NoBrush)
        for far, speed, parts, strength in ((0.505, 5, ((0, 360),), 0.20), (0.525, -7, ((10, 70), (130, 95), (270, 50)), 0.42),
                                            (0.560, 4, ((0, 40), (90, 40), (180, 40), (270, 40)), 0.30), (0.605, -3, ((200, 130), (20, 60)), 0.24)):
            box = QRectF(middle.x() - far * SIZE, middle.y() - far * SIZE, 2 * far * SIZE, 2 * far * SIZE)
            paint.setPen(QPen(see(c, strength), 1.6))
            for start, length in parts:
                paint.drawArc(box, int((start + now * speed) * 16) % 5760, length * 16)
        for i in range(180):
            angle = math.radians(i * 2 + now * 1.5)
            long = i % 15 == 0
            near, far = 0.635 * SIZE, (0.668 if long else 0.647) * SIZE
            paint.setPen(QPen(see(c, 0.65 if long else 0.20), 1.8 if long else 1))
            paint.drawLine(QPointF(middle.x() + math.cos(angle) * near, middle.y() + math.sin(angle) * near),
                           QPointF(middle.x() + math.cos(angle) * far, middle.y() + math.sin(angle) * far))

    def draw_face_scene(self, paint, wide, tall, c, now):
        key = c.name()
        if key not in self.pictures:
            self.pictures[key] = draw_landscape(wide, tall, 1.0, c)
        paint.drawPixmap(0, 0, self.pictures[key])
        if not hasattr(self, "threads"):
            self.threads = grow_threads(wide, tall)
        paint.setCompositionMode(QPainter.CompositionMode_Plus)

        spark = QColor(190, 225, 255) if self.orb.blue else SPARK if orb_window.RED else QColor(255, 236, 190)
        for number, thread in enumerate(self.threads):
            shape = QPolygonF(thread)
            for thick, strength in ((7, 0.07), (1.3, 0.62)):
                paint.setPen(QPen(see(spark, strength), thick, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                paint.drawPolyline(shape)
            paint.setPen(QPen(see(spark, 0.95), 4, Qt.SolidLine, Qt.RoundCap))
            paint.drawPoints(shape)

            # A pulse of light that climbs each thread
            along = ((now * 0.22 + number * 0.37) % 1.4) * (len(thread) - 1)
            if along < len(thread) - 1:
                a, b = thread[int(along)], thread[int(along) + 1]
                spot = a + (b - a) * (along % 1)
                shine = QRadialGradient(spot, 26)
                shine.setColorAt(0, see(QColor(255, 250, 235), 0.9))
                shine.setColorAt(0.3, see(spark, 0.45))
                shine.setColorAt(1, see(spark, 0))
                paint.setPen(Qt.NoPen)
                paint.setBrush(shine)
                paint.drawEllipse(spot, 26, 26)
                paint.setBrush(Qt.NoBrush)
        for x, y, size, speed, warm in self.dust:
            paint.setPen(QPen(see(spark if warm else c, 0.7), size * 1.6, Qt.SolidLine, Qt.RoundCap))
            paint.drawPoint(QPointF((x + 0.01 * math.sin(now * 0.4 + y * 9)) * wide, ((y - now * speed) % 1) * tall))

        middle, scale = QPointF(wide / 2, tall * 0.375), tall * 0.262
        shine = QRadialGradient(middle, scale * 1.9)
        shine.setColorAt(0, see(c, 0.26))
        shine.setColorAt(1, see(c, 0))
        paint.fillRect(self.rect(), shine)

        def ink(strength, heat):
            if self.orb.blue:
                return see(QColor(int(60 + 160 * heat), int(145 + 95 * heat), 255), strength)
            return gold(strength, heat)
        talking = self.orb.mood in ("speaking", "pilot")
        self.orb.face.draw(paint, middle, scale, now, min(1.0, 0.45 + 0.6 * self.orb.now["light"]),
                           min(1.0, self.orb.level * 1.05) if talking else 0, ink,
                           QColor(6, 14, 32, 232) if self.orb.blue else
                           QColor(34, 4, 9, 232) if orb_window.RED else QColor(27, 14, 4, 232), spark)
        if self.orb.mood == "listening":
            for i in range(3):
                part = (now * 0.75 + i / 3) % 1
                paint.setPen(QPen(see(c, 0.8 * math.sin(math.pi * part)), 2 + 5 * self.orb.level))
                paint.drawEllipse(middle, scale * (1.75 - 0.6 * part), scale * (1.75 - 0.6 * part))
        paint.setCompositionMode(QPainter.CompositionMode_SourceOver)

    # ---- Panels ----

    def panel(self, paint, box, c):
        # Dark glass, with bright brackets on two corners
        shape = QPainterPath()
        shape.addRoundedRect(box, 14, 14)
        paint.fillPath(shape, QColor(5, 9, 18, 205) if self.orb.blue else QColor(16, 5, 8, 205) if orb_window.RED else QColor(14, 9, 5, 205))
        shine = QLinearGradient(box.topLeft(), QPointF(box.left(), box.top() + 130))
        shine.setColorAt(0, see(c, 0.10))
        shine.setColorAt(1, see(c, 0))
        paint.fillPath(shape, shine)
        paint.setPen(QPen(see(c, 0.28), 1.2))
        paint.drawPath(shape)
        paint.setPen(QPen(c, 2.4, Qt.SolidLine, Qt.RoundCap))
        paint.setBrush(Qt.NoBrush)
        paint.drawArc(QRectF(box.left(), box.top(), 28, 28), 90 * 16, 90 * 16)
        paint.drawArc(QRectF(box.right() - 28, box.bottom() - 28, 28, 28), 270 * 16, 90 * 16)

    def words(self, paint, x, y, text, font, colour, right=False, shine=0.0):
        paint.setFont(font)
        if right:
            x -= QFontMetricsF(font).horizontalAdvance(text) - font.letterSpacing()
        if shine:
            for push, strength in ((5, 0.035), (3, 0.05), (1.5, 0.07)):
                paint.setPen(see(colour, shine * strength))
                for turn in range(12):
                    paint.drawText(QPointF(x + push * math.cos(turn * math.pi / 6), y + push * math.sin(turn * math.pi / 6)), text)
        paint.setPen(colour)
        paint.drawText(QPointF(x, y), text)

    def heading(self, paint, box, title, c):
        self.words(paint, box.left() + 22, box.top() + 38, title.upper(), code_font(14, True, 3.2), c, shine=0.6)
        spot = QRectF(box.right() - 48, box.top() + 14, 34, 34)
        self.buttons["fold " + title] = spot
        middle, turn = spot.center(), -1 if title in self.shut else 1
        paint.setPen(QPen(see(PAPER, 0.95 if self.over == "fold " + title else 0.6), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        paint.drawPolyline(QPolygonF([middle + QPointF(-5, -2.5 * turn), middle + QPointF(0, 2.5 * turn), middle + QPointF(5, -2.5 * turn)]))

    def meter(self, paint, x, y, wide, level, c, worry=False, thick=4):
        colour = QColor(255, 202, 84) if worry else c
        paint.fillRect(QRectF(x, y, wide, thick), see(c, 0.20))
        paint.fillRect(QRectF(x, y, wide * max(0, min(100, level)) / 100, thick), see(colour, 0.35))
        paint.fillRect(QRectF(x, y + thick * 0.2, wide * max(0, min(100, level)) / 100, thick * 0.6), colour)

    def draw_header(self, paint, wide, c):
        self.words(paint, 40, 56, "\u00b7".join("ULTRON" if orb_window.RED else "DUME"), code_font(29, True, 9), c, shine=1.0)
        self.words(paint, 42, 82, "HOLOGRAM INTERFACE \u00b7 ONLINE", code_font(13, True, 2.4), see(PAPER, 0.82))
        self.words(paint, 42, 104, "Private AI, running only on this Mac", code_font(12), see(PAPER, 0.5))

        x = wide - 40
        for name in ("close", "brain", "face"):
            box = QRectF(x - 58, 30, 58, 58)
            self.buttons[name] = box
            self.draw_button(paint, box, name, c)
            x -= 72
        now = datetime.now()
        self.words(paint, x - 8, 60, f"{now:%I:%M %p}".lower(), code_font(27, True, 1), PAPER, right=True)
        line = f"{now:%a, %-d %b}".upper() + (f" \u00b7 {self.facts['weather'].upper()}" if self.facts.get("weather") else "")
        self.words(paint, x - 8, 86, line, code_font(13, False, 1.8), see(PAPER, 0.7), right=True)

    def draw_button(self, paint, box, name, c):
        lit = self.over == name or (name == "talk" and self.orb.mood == "listening")
        paint.setBrush(Qt.NoBrush)
        shape = QPainterPath()
        shape.addRoundedRect(box, 13, 13)
        paint.fillPath(shape, see(c, 0.24 if lit else 0.07))
        paint.setPen(QPen(see(c, 0.9 if lit else 0.36), 1.3))
        paint.drawPath(shape)
        m = box.center()
        paint.setPen(QPen(PAPER, 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        paint.setBrush(Qt.NoBrush)
        if name == "close":
            paint.drawLine(m + QPointF(-7, -7), m + QPointF(7, 7))
            paint.drawLine(m + QPointF(-7, 7), m + QPointF(7, -7))
        elif name == "face" and self.orb.look == "face":
            paint.drawEllipse(m, 10, 10)                       # back to the orb
            paint.drawEllipse(m, 3, 3)
        elif name == "face":
            paint.drawEllipse(m, 9, 11)
            paint.drawPoint(m + QPointF(-3.5, -2))
            paint.drawPoint(m + QPointF(3.5, -2))
            paint.drawArc(QRectF(m.x() - 4, m.y() + 0.5, 8, 6), 200 * 16, 140 * 16)
        elif name == "brain":
            spots = [QPointF(-8, 4), QPointF(-3, -7), QPointF(7, -5), QPointF(8, 6), QPointF(0, 1)]
            for spot in spots[:4]:
                paint.drawLine(m + spots[4], m + spot)
            paint.setBrush(PAPER)
            for spot in spots:
                paint.drawEllipse(m + spot, 1.8, 1.8)
        elif name == "talk":
            paint.drawRoundedRect(QRectF(m.x() - 4, m.y() - 11, 8, 14), 4, 4)
            paint.drawArc(QRectF(m.x() - 8, m.y() - 7, 16, 15), 180 * 16, 180 * 16)
            paint.drawLine(m + QPointF(0, 8), m + QPointF(0, 12))
        elif name == "send":
            paint.drawPolygon(QPolygonF([m + QPointF(-9, 1), m + QPointF(10, -9), m + QPointF(2, 10), m + QPointF(-1, 3)]))
            paint.drawLine(m + QPointF(-1, 3), m + QPointF(10, -9))

    def draw_transcript(self, paint, c):
        wide, room = 430, self.height() - 330
        if "transcript" in self.shut:
            lines, height = [], 0
        else:
            lines, height = [], 0
            chat = self.chat or [("dume", "Say \u201chey Dume\u201d or press the microphone, then speak. You can also type below.")]
            for who, text in reversed(chat):
                layout, tall = self.wrap(text if len(text) < 460 else text[:457] + "...", QFont("Avenir Next", 15), wide - 44)
                extra = tall + (30 if who == "you" else 14)
                if height + extra > room:
                    break
                lines.insert(0, (who, layout, tall))
                height += extra
        box = QRectF(40, 142, wide, 62 + height + (6 if height else 0))
        self.panel(paint, box, c)
        self.heading(paint, box, "transcript", c)
        y = box.top() + 62
        for number, (who, layout, tall) in enumerate(lines):
            if who == "you" and number:
                y += 16
            # Ultron's words are a little red, so you can tell who said what
            paint.setPen(c if who == "you" else QColor(255, 176, 166) if who == "ultron" else see(PAPER, 0.92))
            layout.draw(paint, QPointF(box.left() + 22, y))
            y += tall + 14

    @staticmethod
    def wrap(text, font, wide):
        layout, option, height = QTextLayout(text, font), QTextOption(), 0
        option.setWrapMode(QTextOption.WordWrap)
        layout.setTextOption(option)
        layout.beginLayout()
        while (line := layout.createLine()).isValid():
            line.setLineWidth(wide)
            line.setPosition(QPointF(0, height))
            height += line.height() * 1.1
        layout.endLayout()
        return layout, height

    def draw_system(self, paint, wide, c):
        f, small, bold = self.facts, code_font(12, False, 0.8), code_font(12.5, True)
        box = QRectF(wide - 450, 142, 410, 62 if "system" in self.shut else 566)
        self.panel(paint, box, c)
        self.heading(paint, box, "system", c)
        if "system" in self.shut:
            return
        left, right, y = box.left() + 22, box.right() - 22, box.top() + 74
        cpu, gpu = f.get("cpu", 0), f.get("gpu", 0)
        ram_free, total = f.get("ram_free", 100), f.get("ram_total", 0)

        # The processor, with a graph of the last minute or so
        self.words(paint, left, y, "PROCESSOR", small, see(PAPER, 0.72))
        self.words(paint, right, y, f"{cpu}%", bold, PAPER, right=True)
        graph = QRectF(left, y + 12, right - left, 36)
        paint.fillRect(graph, see(c, 0.13))
        if len(self.cpu_story) > 1:
            step = graph.width() / 39
            points = [QPointF(graph.right() - (len(self.cpu_story) - 1 - i) * step, graph.bottom() - 2 - level / 100 * (graph.height() - 5))
                      for i, level in enumerate(self.cpu_story)]
            shape = QPainterPath(QPointF(points[0].x(), graph.bottom()))
            for point in points:
                shape.lineTo(point)
            shape.lineTo(graph.bottomRight())
            paint.fillPath(shape, see(c, 0.38))
            paint.setPen(QPen(c, 2))
            paint.drawPolyline(QPolygonF(points))
        y += 78
        half = (right - left - 22) / 2
        for x, name, words, level in ((left, "RAM", f"{total * (100 - ram_free) / 100:.1f} / {total:.0f} GB", 100 - ram_free),
                                      (left + half + 22, "GRAPHICS", f"{gpu}%", gpu)):
            self.words(paint, x, y, name, small, see(PAPER, 0.72))
            self.words(paint, x + half, y, words, bold, PAPER, right=True)
            self.meter(paint, x, y + 11, half, level, c, level >= 90)
        y += 36
        paint.setPen(QPen(see(c, 0.22), 1))
        paint.drawLine(QPointF(left, y), QPointF(right, y))

        # A health ring: the average of everything that has room to spare
        rows = [("CPU FREE", 100 - cpu), ("GPU FREE", 100 - gpu), ("MEMORY FREE", ram_free), ("DISK FREE", f.get("disk_free", 0))]
        if "battery" in f:
            rows.append(("CHARGING" if f.get("charging") else "BATTERY", f["battery"]))
        health = round(sum(level for _, level in rows) / len(rows))
        ring = QRectF(left + 2, y + 34, 88, 88)
        paint.setPen(QPen(see(c, 0.18), 7))
        paint.drawEllipse(ring)
        for thick, strength in ((13, 0.20), (7, 1.0)):
            paint.setPen(QPen(see(c, strength), thick, Qt.SolidLine, Qt.FlatCap))
            paint.drawArc(ring, 90 * 16, -int(360 * 16 * health / 100))
        paint.setPen(PAPER)
        paint.setFont(code_font(20, True))
        paint.drawText(ring.adjusted(0, -8, 0, -8), Qt.AlignCenter, f"{health}%")
        paint.setPen(see(PAPER, 0.7))
        paint.setFont(code_font(9, False, 1.4))
        paint.drawText(ring.adjusted(0, 26, 0, 26), Qt.AlignCenter, "HEALTH")
        row_y = y + 34
        for name, level in rows:
            self.words(paint, left + 112, row_y, name, code_font(11.5, False, 0.5), see(PAPER, 0.75))
            self.meter(paint, left + 224, row_y - 7, 84, level, c, level <= 20)
            self.words(paint, right, row_y, f"{level}%", code_font(11.5, True), QColor(255, 202, 84) if level <= 20 else PAPER, right=True)
            row_y += 24
        y += 158
        paint.setPen(QPen(see(c, 0.22), 1))
        paint.drawLine(QPointF(left, y), QPointF(right, y))

        y += 30
        up = int(time.time() - self.since)
        for name, words in (("BRAIN", "Gemma 4 12B"), ("CHIP", f.get("chip", "").replace("Apple ", "")),
                            ("SPEED", f"{self.speed:.1f} s to answer" if self.speed else "ask me something"),
                            ("EARS", "Whisper, on this Mac"), ("VOICE", "Ultron" if orb_window.RED else "George"),
                            ("AWAKE FOR", f"{up // 3600}h {up % 3600 // 60}m" if up >= 3600 else f"{up // 60}m")):
            self.words(paint, left, y, name, small, see(PAPER, 0.6))
            self.words(paint, right, y, words, QFont("Avenir Next", 14, QFont.Medium), PAPER, right=True)
            y += 29

    def draw_state(self, paint, wide, tall, c):
        mood = self.orb.mood
        text, font = STATES.get(mood, ""), code_font(16, True, 5)
        if self.orb.blue and mood == "idle":
            text = "PILOT MODE"
        y = self.bar.top() - 92
        across = QFontMetricsF(font).horizontalAdvance(text)
        dot = QPointF(wide / 2 - across / 2 - 14, y - 6)
        beat = 1 if mood == "idle" else 1 + 0.35 * math.sin(time.monotonic() * 7)
        paint.setPen(Qt.NoPen)
        paint.setBrush(see(c, 0.25))
        paint.drawEllipse(dot, 11 * beat, 11 * beat)
        paint.setBrush(c)
        paint.drawEllipse(dot, 5, 5)
        paint.setBrush(Qt.NoBrush)
        self.words(paint, wide / 2 - across / 2 + 4, y, text, font, c, shine=0.8)

        # A button that asks him to look at what you're holding
        box = QRectF(wide / 2 - 118, y + 20, 236, 50)
        self.buttons["look"] = box
        shape = QPainterPath()
        shape.addRoundedRect(box, 25, 25)
        paint.fillPath(shape, QColor(12, 5, 7, 225))
        paint.fillPath(shape, see(c, 0.26 if self.over == "look" else 0.05))
        paint.setPen(QPen(see(c, 0.95 if self.over == "look" else 0.65), 1.6))
        paint.drawPath(shape)
        eye = QPointF(box.left() + 40, box.center().y())
        paint.setPen(QPen(PAPER, 1.7))
        lid = QPainterPath(eye + QPointF(-11, 0))
        lid.quadTo(eye + QPointF(0, -12), eye + QPointF(11, 0))
        lid.quadTo(eye + QPointF(0, 12), eye + QPointF(-11, 0))
        paint.drawPath(lid)
        paint.drawEllipse(eye, 3, 3)
        self.words(paint, box.left() + 64, box.center().y() + 6, "LOOK AT THIS", QFont("Avenir Next", 16, QFont.DemiBold), PAPER)

    def draw_bar(self, paint, c):
        self.panel(paint, self.bar, c)
        for name, x in (("talk", self.bar.left() + 14), ("send", self.bar.right() - 70)):
            box = QRectF(x, self.bar.top() + 14, 56, 56)
            self.buttons[name] = box
            self.draw_button(paint, box, name, c)


def bring_forward(widget):
    # Cover the menu bar, and let you type straight away
    objc, get, put = mac_tools()
    address = ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value
    window = get(int(widget.winId()), objc.sel_registerName(b"window"))
    put(window, objc.sel_registerName(b"setLevel:"), 25)
    put(window, objc.sel_registerName(b"setCollectionBehavior:"), 1 + 16 + 256)
    app = get(objc.objc_getClass(b"NSApplication"), objc.sel_registerName(b"sharedApplication"))
    ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_bool)(address)(
        app, objc.sel_registerName(b"activateIgnoringOtherApps:"), True)
    widget.activateWindow()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    hud = Hud()
    hud.show()
    QTimer.singleShot(100, lambda: bring_forward(hud))
    messages = Messages()
    messages.arrived.connect(hud.hear)
    messages.ended.connect(app.quit)
    threading.Thread(target=messages.read, daemon=True).start()
    code = app.exec()
    os._exit(code)
