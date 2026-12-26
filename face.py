# DUME's face: a hologram head made of glowing lines, like contour lines on a map.
# It's sculpted with maths, so there's no picture or 3D model to download.
import math

import numpy as np
import shiboken6
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QRadialGradient

ROWS, POINTS = 86, 84       # contour lines, and points along each one
SHADES = 7                  # steps of brightness for the dots


def bump(x, y, across, down, wide, tall):
    # A smooth hill, used to push parts of the face in and out
    return np.exp(-(((x - across) / wide) ** 2 + ((y - down) / tall) ** 2))


def line_of(xs, ys):
    # Turn numbers into a shape Qt can draw. Copying them all at once is much
    # quicker than making thousands of separate points.
    shape = QPolygonF()
    shape.resize(len(xs))
    room = np.frombuffer(shiboken6.VoidPtr(shape.data(), len(xs) * 16, True), np.float64)
    room[0::2], room[1::2] = xs, ys
    return shape


class Face:
    def __init__(self):
        self.stern = False       # True for Ultron, who doesn't smile
        # Start with a head shape. y goes from -1 (top) to 1 (chin).
        y, along = np.meshgrid(np.linspace(-0.985, 0.985, ROWS), np.linspace(-1, 1, POINTS), indexing="ij")
        along = np.sin(along * math.pi / 2 * 0.985)  # more points near the edges
        top = np.sqrt(np.clip(1 - np.abs(np.clip(y, -1, 0)) ** 2.3, 0, 1))
        cheek = 1 - 0.13 * np.clip(y / 0.55, 0, 1) ** 1.8                 # in towards the jaw
        jaw = np.sqrt(np.clip(1 - np.clip((y - 0.40) / 0.60, 0, 1) ** 2.5, 0, 1))
        half = 0.80 * top * cheek * jaw * (1 - 0.13 * np.clip((y - 0.45) / 0.5, 0, 1))
        x = along * half
        deep = np.sqrt(np.clip(1 - np.abs(y) ** 3.2, 0, 1))
        z = 0.74 * np.clip(1 - np.abs(along) ** 2.35, 0, 1) ** 0.62 * deep
        side = np.abs(x)

        # Then sculpt it
        bridge = np.clip((y + 0.25) / 0.45, 0, 1) ** 1.25 / (1 + np.exp((y - 0.205) / 0.013))
        z += 0.250 * bridge * np.exp(-(x / (0.058 + 0.050 * np.clip(y + 0.15, 0, 1))) ** 2)      # nose
        z += 0.085 * bump(side, y, 0.098, 0.172, 0.043, 0.042)                                    # nostrils
        z -= 0.165 * bump(side, y, 0.290, -0.120, 0.150, 0.075)                                   # eye sockets
        z += 0.100 * bump(side, y, 0.280, -0.245, 0.210, 0.045)                                   # brow
        z += 0.095 * bump(side, y, 0.430, 0.065, 0.150, 0.100)                                    # cheekbones
        z -= 0.085 * bump(side, y, 0.440, 0.380, 0.130, 0.170)                                    # hollow cheeks
        z -= 0.030 * bump(x, y, 0, 0.300, 0.035, 0.050)                                           # under the nose
        z += 0.100 * bump(x, y, 0, 0.412, 0.175, 0.030) + 0.110 * bump(x, y, 0, 0.523, 0.150, 0.036)   # lips
        z -= 0.075 * bump(x, y, 0, 0.466, 0.215, 0.013)                                           # between the lips
        z -= 0.070 * bump(x, y, 0, 0.620, 0.170, 0.038)                                           # under the lips
        z += 0.120 * bump(x, y, 0, 0.785, 0.190, 0.085)                                           # chin
        z += 0.030 * bump(side, y, 0.500, 0.640, 0.120, 0.140)                                    # jaw
        self.x, self.y, self.z = x, y, z

        # How much each point moves when the mouth opens
        self.lower = np.clip((y - 0.466) / 0.02, 0, 1) * np.exp(-(x / 0.40) ** 2) * (1 - 0.55 * np.clip((y - 0.75) / 0.25, 0, 1))
        self.upper = bump(x, y, 0, 0.412, 0.19, 0.045)
        self.lines_down = [int(c) for c in np.linspace(3, POINTS - 4, 19)]

        # Where the eyes and mouth are in the grid
        def nearest(across, down):
            return np.unravel_index(np.argmin((x - across) ** 2 + (y - down) ** 2), x.shape)
        self.eyes = [nearest(-0.285, -0.125), nearest(0.285, -0.125)]
        self.lip = nearest(0, 0.440)
        self.under_lip = nearest(0, 0.500)

        # A neck and shoulders that fade away
        ny, na = np.meshgrid(np.linspace(0.86, 1.62, 22), np.linspace(-1, 1, 60), indexing="ij")
        wide = 0.40 + 1.25 * np.clip((ny - 1.16) / 0.46, 0, 1) ** 1.7
        drop = 0.16 * np.clip((ny - 1.16) / 0.46, 0, 1) * np.abs(na) ** 1.6
        self.shoulders = self.shape_shoulders()
        self.mind = self.grow_mind()
        self.neck = (na * wide, ny + drop, 0.32 * np.sqrt(np.clip(1 - na ** 2, 0, 1)) - 0.22)

    def shape_shoulders(self):
        # A neck that runs into wide shoulders, for the full-screen display
        y, along = np.meshgrid(np.linspace(0.80, 2.25, 44), np.linspace(-1, 1, 120), indexing="ij")
        out = np.clip((y - 1.12) / 0.52, 0, 1)
        wide = 0.41 + 1.55 * out ** 1.9 + 0.45 * np.clip(y - 1.64, 0, 1)
        drop = 0.34 * out ** 1.2 * np.abs(along) ** 2.2
        return along * wide, y + drop, 0.36 * np.sqrt(np.clip(1 - along ** 2, 0, 1)) - 0.24

    def draw(self, paint, middle, scale, now, light, mouth, gold, shade=None, spark=None):
        # light is how bright he is, mouth is how open it is (0 to 1).
        # shade adds solid shoulders in that colour, and spark adds a glowing mind
        turn = 0.30 * math.sin(now * 0.43) + 0.08 * math.sin(now * 1.07)
        nod = 0.10 + 0.05 * math.sin(now * 0.61) + 0.03 * mouth
        ct, st, cn, sn = math.cos(turn), math.sin(turn), math.cos(nod), math.sin(nod)

        def place(x, y, z):
            # Turn a 3D point and flatten it onto the screen
            x, z = x * ct + z * st, z * ct - x * st
            y = y * 1.10
            y, z = y * cn - z * sn, y * sn + z * cn
            near = 3.8 / (3.8 - z)
            return middle.x() + x * scale * near, middle.y() + y * scale * near, z

        y = self.y + 0.125 * mouth * self.lower - 0.014 * mouth * self.upper
        px, py, _ = place(self.x, y, self.z)

        # Work out which way each bit of skin faces, so that light falls on it from above
        down, along = np.gradient(self.z)
        ydown, _ = np.gradient(self.y)
        _, across = np.gradient(self.x)
        slope_x = along / np.where(np.abs(across) < 1e-3, 1e-3, across)
        slope_y = down / np.where(np.abs(ydown) < 1e-3, 1e-3, ydown)
        size = np.sqrt(slope_x ** 2 + slope_y ** 2 + 1)
        lit = np.clip((0.35 * slope_x + 0.80 * slope_y + 0.50) / size, 0, 1)
        edge = np.clip(1 - 1 / size, 0, 1) ** 1.5
        bright = np.clip(0.14 + 1.05 * lit ** 1.7 + 0.30 * edge, 0, 1)

        paint.setBrush(Qt.NoBrush)
        body = shade is not None
        nx, ny, _ = place(*(self.shoulders if body else self.neck))
        if body:
            # Fill him in, so you can't see the mountains through him
            paint.setCompositionMode(QPainter.CompositionMode_SourceOver)
            paint.setPen(Qt.NoPen)
            paint.setBrush(shade)
            paint.drawPolygon(line_of(np.concatenate([nx[:, 0], nx[::-1, -1]]), np.concatenate([ny[:, 0], ny[::-1, -1]])))
            paint.setBrush(Qt.NoBrush)
            paint.setCompositionMode(QPainter.CompositionMode_Plus)
        for row in range(nx.shape[0]):
            fade = 1 if body else (1 - row / nx.shape[0]) ** 0.8
            paint.setPen(QPen(gold((0.34 if body else 0.26) * fade * light, 0.12), 1))
            paint.drawPolyline(line_of(nx[row], ny[row]))
        if body:
            # A bright outline down the neck and along the shoulders
            for side in (0, -1):
                for wide, strength in ((9, 0.10), (4, 0.25), (1.6, 0.9)):
                    paint.setPen(QPen(gold(strength * light, 0.35), wide))
                    paint.drawPolyline(line_of(nx[:, side], ny[:, side]))
            paint.setPen(QPen(gold(0.45 * light, 0.3), 1.6, Qt.SolidLine, Qt.SquareCap))
            paint.drawPoints(line_of(nx[:, ::3].ravel(), ny[:, ::3].ravel()))

        if body:
            # His head goes in front of his neck
            rows = np.arange(ROWS)
            left, right = px.argmin(axis=1), px.argmax(axis=1)
            paint.setCompositionMode(QPainter.CompositionMode_SourceOver)
            paint.setPen(Qt.NoPen)
            paint.setBrush(shade)
            paint.drawPolygon(line_of(np.concatenate([px[rows, left], px[rows, right][::-1]]),
                                      np.concatenate([py[rows, left], py[rows, right][::-1]])))
            paint.setBrush(Qt.NoBrush)
            paint.setCompositionMode(QPainter.CompositionMode_Plus)
        if spark is not None:
            self.draw_mind(paint, place, scale, now, light, spark)

        # Lines across the face, with a brighter one that scans down it
        scan = (now * 0.33) % 1.5
        for row in range(ROWS):
            close = max(0.0, 1 - abs(row / ROWS - scan) * 24)
            paint.setPen(QPen(gold((0.15 + 0.5 * close) * light, 0.15 + 0.6 * close), 1))
            paint.drawPolyline(line_of(px[row], py[row]))
        paint.setPen(QPen(gold(0.10 * light, 0.1), 1))
        for column in self.lines_down:
            paint.drawPolyline(line_of(px[:, column], py[:, column]))

        # Dots, brighter where the light falls. Drawing them in groups keeps it quick.
        flat_x, flat_y = px.ravel(), py.ravel()
        paint.setRenderHint(QPainter.Antialiasing, False)
        steps = np.clip((bright * SHADES).astype(int), 0, SHADES - 1).ravel()
        for step in range(1, SHADES):
            here = steps == step
            if here.any():
                part = step / (SHADES - 1)
                paint.setPen(QPen(gold((0.08 + 0.92 * part ** 1.5) * light, 0.10 + 0.72 * part), 1.0 + 1.3 * part,
                                  Qt.SolidLine, Qt.SquareCap))
                paint.drawPoints(line_of(flat_x[here], flat_y[here]))
        paint.setRenderHint(QPainter.Antialiasing, True)

        self.draw_mouth(paint, px, py, scale, light, mouth, gold)
        self.draw_eyes(paint, px, py, scale, now, light, ct, gold)

    def grow_mind(self):
        # Threads that wander out from the middle of his head, like nerves
        pick, threads = np.random.default_rng(4), []
        for _ in range(90):
            way = pick.normal(0, 1, 3)
            way /= np.linalg.norm(way)
            spots = [np.array([0.0, -0.52, 0.05])]
            for _ in range(pick.integers(6, 15)):
                way = way + pick.normal(0, 0.55, 3)
                way /= np.linalg.norm(way)
                spots.append(spots[-1] + way * np.array([0.045, 0.030, 0.035]))
            threads.append(np.array(spots))
        return threads

    def draw_mind(self, paint, place, scale, now, light, spark):
        # The threads take turns to light up
        def ink(strength):
            colour = QColor(spark)
            colour.setAlphaF(max(0.0, min(1.0, strength * light)))
            return colour
        x, y, _ = place(0.0, -0.52, 0.05)
        shine = QRadialGradient(QPointF(x, y), 0.50 * scale)
        shine.setColorAt(0, ink(0.75))
        shine.setColorAt(0.12, ink(0.32))
        shine.setColorAt(1, ink(0))
        paint.setPen(Qt.NoPen)
        paint.setBrush(shine)
        paint.drawEllipse(QPointF(x, y), 0.50 * scale, 0.50 * scale)
        paint.setBrush(Qt.NoBrush)
        for number, thread in enumerate(self.mind):
            pulse = max(0.0, math.sin(now * 1.7 + number * 2.4)) ** 3
            tx, ty, _ = place(thread[:, 0], thread[:, 1], thread[:, 2])
            paint.setPen(QPen(ink(0.30 + 0.60 * pulse), 1.0 + 0.5 * pulse))
            paint.drawPolyline(line_of(tx, ty))

    def draw_eyes(self, paint, px, py, scale, now, light, facing, gold):
        # He blinks every few seconds, and sometimes twice
        beat = now % 4.3
        shut = max(0.0, 1 - abs(beat - 0.10) / 0.09, (1 - abs(beat - 0.38) / 0.09) if int(now / 4.3) % 3 == 0 else 0)
        glance = 0.026 * math.sin(now * 0.9) + 0.012 * math.sin(now * 2.3)
        for side, spot in zip((-1, 1), self.eyes):
            x, y = px[spot], py[spot]
            wide, tall = 0.128 * scale * facing, 0.050 * scale * max(0.05, 1 - shut)
            glow = QRadialGradient(QPointF(x, y), wide * 1.8)
            glow.setColorAt(0, gold(0.42 * light, 0.5))
            glow.setColorAt(1, gold(0, 0))
            paint.setPen(Qt.NoPen)
            paint.setBrush(glow)
            paint.drawEllipse(QPointF(x, y), wide * 1.8, wide * 1.1)

            # An almond shape with sharp corners, and the outer corner a little higher
            part = np.linspace(-1, 1, 21)
            lift = -side * part * (0.034 if self.stern else 0.016) * scale
            curve = np.clip(1 - np.abs(part) ** 2.1, 0, 1)
            xs = np.concatenate([x + part * wide, x + part[::-1] * wide])
            top = tall * (0.55 if self.stern else 1)       # narrow eyes
            ys = np.concatenate([y + lift - top * curve, y + lift[::-1] + 0.62 * tall * curve[::-1]])
            paint.setBrush(gold(0.30 * light, 0.35))
            paint.setPen(QPen(gold(0.95 * light, 0.85), 1.6))
            paint.drawPolygon(line_of(xs, ys))
            if shut < 0.55:
                eye = QPointF(x + glance * scale, y - 0.05 * tall)
                paint.setPen(QPen(gold(0.9 * light, 0.8), 1.4))
                paint.setBrush(gold(0.45 * light, 0.6))
                paint.drawEllipse(eye, 0.042 * scale * facing, min(0.042 * scale, tall * 0.92))
                paint.setPen(Qt.NoPen)
                paint.setBrush(gold(1.0 * light, 1.0))
                paint.drawEllipse(eye, 0.017 * scale, min(0.017 * scale, tall * 0.8))
        paint.setBrush(Qt.NoBrush)

    def draw_mouth(self, paint, px, py, scale, light, mouth, gold):
        # A soft line when it's closed, and light shining out when he talks
        x = px[self.lip]
        top, under = py[self.lip] + 0.024 * scale, py[self.under_lip] - 0.030 * scale
        wide = 0.200 * scale * (1 - 0.16 * mouth)
        part = np.linspace(-1, 1, 25)
        curve = np.clip(1 - np.abs(part) ** 3.4, 0, 1) ** 0.75
        rise = (0.012 if self.stern else -0.014) * scale * np.abs(part) ** 2         # DUME smiles, and Ultron doesn't
        gap = max(under - top, 0) * 0.85 * min(1, mouth * 4)
        xs = np.concatenate([x + part * wide, x + part[::-1] * wide])
        ys = np.concatenate([top + rise, top + rise[::-1] + gap * curve[::-1]])
        if mouth > 0.03:
            glow = QRadialGradient(QPointF(x, top + gap / 2), wide * 1.15)
            glow.setColorAt(0, gold(0.55 * light * mouth, 0.6))
            glow.setColorAt(1, gold(0, 0))
            paint.setPen(Qt.NoPen)
            paint.setBrush(glow)
            paint.drawEllipse(QPointF(x, top + gap / 2), wide * 1.15, wide * 0.7)
        paint.setBrush(gold(0.55 * light * min(1, mouth * 3), 0.7))
        paint.setPen(QPen(gold(0.80 * light, 0.6), 1.5))
        paint.drawPolygon(line_of(xs, ys))
        paint.setBrush(Qt.NoBrush)
