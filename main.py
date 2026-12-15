#!/usr/bin/env python3
"""Deny Everything: The Golden Retriever Sofa Cushion Contest.

A program that draws one editorial cartoon, at runtime, with only the
Python standard library: a golden retriever sitting proudly in the middle
of an exploded sofa cushion, white fluff everywhere, wearing the calm of a
dog who is certain nothing happened. It writes /output/entry.png
(1024x1024, well under 1 MiB).

No image files are read or copied: every shape, the dog, the sofa, the
fluff and the lettering are rasterised here from coordinates.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import math
import struct
import zlib

W = 1024
H = 1024
SS = 2  # supersampling factor: draw at 2048, downsample to 1024
SW = W * SS
SH = H * SS

# ---- limited punchy editorial palette -------------------------------------
INK = (43, 29, 18)        # dark outline brown
WALL = (246, 231, 198)    # warm cream wall
WALL_SHADE = (238, 218, 175)
FLOOR = (217, 160, 102)   # wood floor
FLOOR_DARK = (196, 138, 82)
RUG = (122, 74, 120)      # plum rug
SOFA = (196, 85, 45)      # terracotta sofa
SOFA_DARK = (158, 61, 31)
SOFA_LIGHT = (224, 120, 64)
CUSHION = (232, 138, 78)
FLUFF = (255, 255, 255)
FLUFF_SHADE = (232, 226, 213)
GOLD = (232, 169, 61)     # retriever gold
GOLD_DARK = (201, 138, 43)
GOLD_LIGHT = (242, 192, 99)
CREAM = (246, 227, 184)   # chest / muzzle cream
NOSE = (32, 22, 16)
BUBBLE = (255, 255, 255)
TEAL = (46, 120, 110)     # picture-frame accent


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


class Canvas:
    """RGB canvas drawn at SSx resolution, downsampled on write."""

    def __init__(self):
        self.px = bytearray(SW * SH * 3)
        self.fill_rect(0, 0, SW, SH, WALL)

    def _off(self, x, y):
        return (y * SW + x) * 3

    def set_px(self, x, y, c):
        if 0 <= x < SW and 0 <= y < SH:
            o = self._off(x, y)
            self.px[o] = c[0]
            self.px[o + 1] = c[1]
            self.px[o + 2] = c[2]

    def hspan(self, x0, x1, y, c):
        """Fill one horizontal run (in SS coordinates)."""
        if y < 0 or y >= SH:
            return
        x0 = clamp(int(x0), 0, SW - 1)
        x1 = clamp(int(x1), 0, SW - 1)
        if x1 < x0:
            return
        o = self._off(x0, y)
        n = x1 - x0 + 1
        self.px[o:o + n * 3] = bytes(c) * n

    def fill_rect(self, x, y, w, h, c):
        for yy in range(int(y), int(y + h)):
            self.hspan(x, x + w - 1, yy, c)

    def fill_circle(self, cx, cy, r, c):
        cx, cy, r = int(cx), int(cy), int(r)
        for yy in range(cy - r, cy + r + 1):
            dy = yy - cy
            dx = int(math.sqrt(max(0, r * r - dy * dy)))
            self.hspan(cx - dx, cx + dx, yy, c)

    def disc(self, cx, cy, r, fill, outline=None, lw=0):
        """Filled circle, optionally with a thick outline ring."""
        if outline is not None and lw > 0:
            self.fill_circle(cx, cy, r + lw, outline)
        self.fill_circle(cx, cy, r, fill)

    def fill_ellipse(self, cx, cy, rx, ry, c):
        cx, cy, rx, ry = int(cx), int(cy), int(rx), int(ry)
        for yy in range(cy - ry, cy + ry + 1):
            dy = (yy - cy) / float(ry)
            dx = int(rx * math.sqrt(max(0.0, 1.0 - dy * dy)))
            self.hspan(cx - dx, cx + dx, yy, c)

    def ellipse(self, cx, cy, rx, ry, fill, outline=None, lw=0):
        if outline is not None and lw > 0:
            self.fill_ellipse(cx, cy, rx + lw, ry + lw, outline)
        self.fill_ellipse(cx, cy, rx, ry, fill)

    def fill_poly(self, pts, c):
        """Scanline polygon fill. pts: list of (x, y) in SS coords."""
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys)), int(max(ys))
        edges = []
        n = len(pts)
        for i in range(n):
            x0, y0e = pts[i]
            x1, y1e = pts[(i + 1) % n]
            if y0e == y1e:
                continue
            edges.append((x0, y0e, x1, y1e))
        for yy in range(y0, y1 + 1):
            xs = []
            for x0, y0e, x1, y1e in edges:
                if (y0e <= yy < y1e) or (y1e <= yy < y0e):
                    t = (yy - y0e) / (y1e - y0e)
                    xs.append(x0 + t * (x1 - x0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.hspan(xs[i], xs[i + 1], yy, c)

    def poly(self, pts, fill, outline=None, lw=0):
        if outline is not None and lw > 0:
            n = len(pts)
            for i in range(n):
                self.line(pts[i], pts[(i + 1) % n], lw * 2, outline)
        self.fill_poly(pts, fill)

    def line(self, p0, p1, w, c):
        """Thick line as a filled polygon (square caps)."""
        (x0, y0), (x1, y1) = p0, p1
        dx, dy = x1 - x0, y1 - y0
        L = math.hypot(dx, dy)
        if L == 0:
            self.fill_circle(x0, y0, w / 2.0, c)
            return
        nx, ny = -dy / L * w / 2.0, dx / L * w / 2.0
        self.fill_poly([
            (x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
            (x1 - nx, y1 - ny), (x0 - nx, y0 - ny),
        ], c)

    def rrect(self, x, y, w, h, r, fill, outline=None, lw=0):
        """Rounded rectangle in SS coords."""
        if outline is not None and lw > 0:
            self.rrect(x - lw, y - lw, w + 2 * lw, h + 2 * lw, r + lw,
                       outline)
        self.fill_rect(x + r, y, w - 2 * r, h, fill)
        self.fill_rect(x, y + r, w, h - 2 * r, fill)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.fill_circle(cx, cy, r, fill)

    def arc(self, cx, cy, r, a0, a1, w, c):
        """Thick arc (angles in radians), drawn as short line segments."""
        steps = max(4, int(abs(a1 - a0) * r / 6))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            p = (cx + r * math.cos(a), cy + r * math.sin(a))
            if prev is not None:
                self.line(prev, p, w, c)
            prev = p


# ---- tiny 5x7 bitmap font (uppercase + digits + punctuation) -------------
FONT = {
    'A': ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    'B': ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    'C': ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    'D': ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    'E': ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    'F': ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    'G': ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    'H': ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    'I': ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    'J': ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    'K': ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    'L': ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    'M': ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    'N': ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    'O': ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    'P': ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    'Q': ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    'R': ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    'S': ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    'T': ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    'U': ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    'V': ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    'W': ("10001", "10001", "10001", "10101", "10101", "10101", "01010"),
    'X': ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    'Y': ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    'Z': ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    '0': ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    '1': ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    '2': ("01110", "10001", "00001", "00110", "01000", "10000", "11111"),
    '3': ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    '4': ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    '5': ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    '6': ("00110", "01000", "10000", "11110", "10001", "10001", "01110"),
    '7': ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    '8': ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    '9': ("01110", "10001", "10001", "01111", "00001", "00010", "01100"),
    ' ': ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
    '.': ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    ',': ("00000", "00000", "00000", "00000", "01100", "00100", "01000"),
    '!': ("00100", "00100", "00100", "00100", "00100", "00000", "00100"),
    '?': ("01110", "10001", "00001", "00110", "00100", "00000", "00100"),
    "'": ("00100", "00100", "01000", "00000", "00000", "00000", "00000"),
    '-': ("00000", "00000", "00000", "01110", "00000", "00000", "00000"),
    ':': ("00000", "01100", "01100", "00000", "01100", "01100", "00000"),
}


def text_width(s, scale):
    return len(s) * 6 * scale - scale


def draw_text(cv, s, cx, y, scale, color):
    """Draw centred text; y is the top, scale is px per font cell (1024-space)."""
    s = s.upper()
    w = text_width(s, scale)
    x = int(cx - w / 2)
    y = int(y)
    for ch in s:
        glyph = FONT.get(ch, FONT[' '])
        for row in range(7):
            bits = glyph[row]
            for col in range(5):
                if bits[col] == '1':
                    cv.fill_rect((x + col * scale) * SS, (y + row * scale) * SS,
                                 scale * SS, scale * SS, color)
        x += 6 * scale


# ---- scene ----------------------------------------------------------------
def draw_room(cv):
    # floor + rug
    cv.fill_rect(0, 660 * SS, SW, SH - 660 * SS, FLOOR)
    for i in range(6):  # floor plank seams
        y = (700 + i * 52) * SS
        cv.line((0, y), (SW, y), 3 * SS, FLOOR_DARK)
    cv.rrect(300 * SS, 880 * SS, 424 * SS, 130 * SS, 26 * SS, RUG, INK, 5 * SS)
    cv.rrect(330 * SS, 905 * SS, 364 * SS, 80 * SS, 18 * SS, (146, 92, 140),
             INK, 4 * SS)
    # framed picture on the wall: an intact cushion, labelled BEFORE
    cv.rrect(84 * SS, 84 * SS, 210 * SS, 168 * SS, 10 * SS, TEAL, INK, 6 * SS)
    cv.rrect(100 * SS, 100 * SS, 178 * SS, 136 * SS, 6 * SS, WALL, INK, 4 * SS)
    cv.rrect(128 * SS, 128 * SS, 122 * SS, 56 * SS, 16 * SS, CUSHION, INK, 5 * SS)
    cv.line((150 * SS, 142 * SS), (228 * SS, 142 * SS), 5 * SS, SOFA_DARK)
    draw_text(cv, "BEFORE", 189, 198, 4, INK)


def fluff_puff(cv, cx, cy, r, outline=True):
    """A fluffy white puff: cluster of overlapping circles, clean silhouette."""
    parts = ((-0.55, 0.15, 0.62), (0.55, 0.15, 0.62),
             (0.0, -0.35, 0.68), (-0.3, 0.45, 0.55),
             (0.3, 0.45, 0.55), (0.0, 0.1, 0.8))
    if outline:
        for dx, dy, rr in parts:
            cv.disc((cx + dx * r) * SS, (cy + dy * r) * SS,
                    (rr * r + 4) * SS, INK)
    for dx, dy, rr in parts:
        cv.disc((cx + dx * r) * SS, (cy + dy * r) * SS, rr * r * SS, FLUFF)
    cv.disc((cx - 0.25 * r) * SS, (cy + 0.35 * r) * SS, 0.28 * r * SS,
            FLUFF_SHADE)


def draw_sofa(cv):
    # sofa back + arms + base (terracotta, bold shapes)
    cv.rrect(60 * SS, 470 * SS, 904 * SS, 220 * SS, 34 * SS, SOFA, INK, 7 * SS)
    # intact left back cushion
    cv.rrect(96 * SS, 492 * SS, 300 * SS, 150 * SS, 26 * SS, CUSHION, INK, 6 * SS)
    cv.line((120 * SS, 512 * SS), (372 * SS, 512 * SS), 5 * SS, SOFA_DARK)
    cv.line((120 * SS, 622 * SS), (372 * SS, 622 * SS), 5 * SS, SOFA_DARK)
    # intact right back cushion
    cv.rrect(628 * SS, 492 * SS, 300 * SS, 150 * SS, 26 * SS, CUSHION, INK, 6 * SS)
    cv.line((652 * SS, 512 * SS), (904 * SS, 512 * SS), 5 * SS, SOFA_DARK)
    cv.line((652 * SS, 622 * SS), (904 * SS, 622 * SS), 5 * SS, SOFA_DARK)
    # the middle back cushion: slumped, torn, half its stuffing gone
    cv.poly([(420 * SS, 500 * SS), (604 * SS, 500 * SS), (596 * SS, 640 * SS),
             (428 * SS, 640 * SS)], (206, 104, 58), INK, 6 * SS)
    # torn fabric flaps sticking up from the burst middle seat cushion
    cv.poly([(430 * SS, 660 * SS), (470 * SS, 596 * SS), (500 * SS, 660 * SS)],
            SOFA_DARK, INK, 5 * SS)
    cv.poly([(560 * SS, 660 * SS), (600 * SS, 600 * SS), (620 * SS, 660 * SS)],
            SOFA_DARK, INK, 5 * SS)
    # seat base + arms
    cv.rrect(60 * SS, 660 * SS, 904 * SS, 110 * SS, 26 * SS, SOFA, INK, 7 * SS)
    cv.rrect(60 * SS, 640 * SS, 110 * SS, 150 * SS, 30 * SS, SOFA_LIGHT, INK, 7 * SS)
    cv.rrect(854 * SS, 640 * SS, 110 * SS, 150 * SS, 30 * SS, SOFA_LIGHT, INK, 7 * SS)
    # sofa legs
    cv.fill_rect(100 * SS, 770 * SS, 34 * SS, 34 * SS, INK)
    cv.fill_rect(890 * SS, 770 * SS, 34 * SS, 34 * SS, INK)
    # burst seam: jagged white tear across the middle seat cushion
    cv.poly([(420 * SS, 690 * SS), (455 * SS, 664 * SS), (478 * SS, 692 * SS),
             (512 * SS, 660 * SS), (545 * SS, 690 * SS), (578 * SS, 664 * SS),
             (604 * SS, 690 * SS), (604 * SS, 716 * SS), (420 * SS, 716 * SS)],
            FLUFF, INK, 5 * SS)


def draw_fluff(cv):
    # the big explosion cloud bursting out of the cushion, behind the dog
    fluff_puff(cv, 400, 560, 78)
    fluff_puff(cv, 512, 500, 92)
    fluff_puff(cv, 624, 560, 78)
    fluff_puff(cv, 452, 452, 60)
    fluff_puff(cv, 572, 452, 60)
    fluff_puff(cv, 512, 408, 52)
    # fluff raining down on the sofa arms and the floor
    fluff_puff(cv, 120, 640, 42)
    fluff_puff(cv, 905, 645, 42)
    fluff_puff(cv, 250, 800, 46)
    fluff_puff(cv, 790, 805, 46)
    fluff_puff(cv, 330, 880, 34)
    fluff_puff(cv, 700, 880, 34)
    fluff_puff(cv, 180, 930, 30)
    fluff_puff(cv, 850, 935, 30)
    # small drifting wisps in the air
    for cx, cy, r in ((180, 380, 16), (300, 300, 13), (700, 300, 14),
                      (830, 380, 16), (250, 470, 12), (770, 470, 12),
                      (90, 560, 13), (935, 560, 13), (640, 250, 11),
                      (390, 250, 11)):
        cv.disc(cx * SS, cy * SS, r * SS, FLUFF, INK, 3 * SS)


# ---- the dog ---------------------------------------------------------------
def draw_dog(cv):
    # wagging tail, peeking out behind the body on the right
    cv.arc(640 * SS, 700 * SS, 62 * SS, -1.2, 0.9, 26 * SS, INK)
    cv.arc(640 * SS, 700 * SS, 62 * SS, -1.2, 0.9, 16 * SS, GOLD)
    cv.disc(700 * SS, 648 * SS, 15 * SS, GOLD, INK, 4 * SS)
    # floppy ears first, so they tuck behind the head
    cv.poly([(418 * SS, 410 * SS), (448 * SS, 402 * SS), (452 * SS, 520 * SS),
             (420 * SS, 568 * SS), (398 * SS, 500 * SS)], GOLD_DARK, INK, 5 * SS)
    cv.poly([(606 * SS, 410 * SS), (576 * SS, 402 * SS), (572 * SS, 520 * SS),
             (604 * SS, 568 * SS), (626 * SS, 500 * SS)], GOLD_DARK, INK, 5 * SS)
    # sitting body: wide haunches, proud chest
    cv.ellipse(512 * SS, 700 * SS, 128 * SS, 108 * SS, GOLD, INK, 6 * SS)
    cv.ellipse(512 * SS, 606 * SS, 88 * SS, 96 * SS, GOLD, INK, 6 * SS)
    # cream chest patch
    cv.ellipse(512 * SS, 648 * SS, 56 * SS, 78 * SS, CREAM, INK, 5 * SS)
    # back paws peeking out at the sides
    cv.ellipse(398 * SS, 772 * SS, 34 * SS, 20 * SS, CREAM, INK, 5 * SS)
    cv.ellipse(626 * SS, 772 * SS, 34 * SS, 20 * SS, CREAM, INK, 5 * SS)
    # front legs, planted straight and proper
    cv.rrect(452 * SS, 640 * SS, 52 * SS, 150 * SS, 20 * SS, GOLD, INK, 5 * SS)
    cv.rrect(520 * SS, 640 * SS, 52 * SS, 150 * SS, 20 * SS, GOLD, INK, 5 * SS)
    cv.ellipse(478 * SS, 790 * SS, 30 * SS, 16 * SS, CREAM, INK, 5 * SS)
    cv.ellipse(546 * SS, 790 * SS, 30 * SS, 16 * SS, CREAM, INK, 5 * SS)
    cv.line((470 * SS, 782 * SS), (470 * SS, 800 * SS), 3 * SS, INK)
    cv.line((486 * SS, 782 * SS), (486 * SS, 800 * SS), 3 * SS, INK)
    cv.line((538 * SS, 782 * SS), (538 * SS, 800 * SS), 3 * SS, INK)
    cv.line((554 * SS, 782 * SS), (554 * SS, 800 * SS), 3 * SS, INK)
    # head: big, round, utterly unbothered
    cv.ellipse(512 * SS, 470 * SS, 106 * SS, 96 * SS, GOLD, INK, 6 * SS)
    # muzzle
    cv.ellipse(512 * SS, 512 * SS, 62 * SS, 40 * SS, CREAM, INK, 5 * SS)
    # nose
    cv.ellipse(512 * SS, 482 * SS, 20 * SS, 14 * SS, NOSE)
    cv.disc(505 * SS, 477 * SS, 4 * SS, (120, 110, 100))
    # smug half-lidded eyes, glancing sideways (away from the crime scene)
    for ex in (462, 562):
        cv.ellipse(ex * SS, 448 * SS, 14 * SS, 16 * SS, (255, 255, 255), INK, 4 * SS)
        cv.disc((ex - 4) * SS, 450 * SS, 7 * SS, NOSE)
        cv.disc((ex - 6) * SS, 447 * SS, 2 * SS, (255, 255, 255))
        # heavy upper lid: the "I have no idea what you mean" lid
        cv.ellipse(ex * SS, 436 * SS, 16 * SS, 10 * SS, GOLD)
        cv.line(((ex - 16) * SS, 440 * SS), ((ex + 16) * SS, 438 * SS), 5 * SS, INK)
    # eyebrows: one raised higher than the other, pure smugness
    cv.line((444 * SS, 414 * SS), (478 * SS, 404 * SS), 7 * SS, INK)
    cv.line((546 * SS, 410 * SS), (580 * SS, 402 * SS), 7 * SS, INK)
    # the smug little smile, upturned on one side
    cv.arc(512 * SS, 512 * SS, 30 * SS, 0.35, 1.15, 5 * SS, INK)
    cv.line((540 * SS, 528 * SS), (556 * SS, 516 * SS), 5 * SS, INK)
    # a tuft of the victim's fluff, worn on the head like a crown
    fluff_puff(cv, 512, 372, 26, outline=False)
    cv.disc(500 * SS, 362 * SS, 5 * SS, FLUFF_SHADE)
    # fluff stuck to one ear and on the chest: the evidence, ignored
    cv.disc(408 * SS, 540 * SS, 12 * SS, FLUFF, INK, 3 * SS)
    cv.disc(540 * SS, 690 * SS, 10 * SS, FLUFF, INK, 3 * SS)


def draw_bubble(cv):
    # speech bubble: the denial, in the dog's own words
    cv.poly([(620 * SS, 256 * SS), (690 * SS, 256 * SS), (598 * SS, 352 * SS)],
            BUBBLE, INK, 5 * SS)
    cv.rrect(560 * SS, 60 * SS, 410 * SS, 200 * SS, 30 * SS, BUBBLE, INK, 6 * SS)
    draw_text(cv, "IT WASN'T", 765, 96, 7, INK)
    draw_text(cv, "ME.", 765, 168, 7, INK)


# ---- PNG encoding (pure stdlib) --------------------------------------------
def write_png(path, cv):
    raw = bytearray()
    for y in range(H):
        raw.append(0)  # filter: none
        for x in range(W):
            r = g = b = 0
            for dy in range(SS):
                for dx in range(SS):
                    o = ((y * SS + dy) * SW + (x * SS + dx)) * 3
                    r += cv.px[o]
                    g += cv.px[o + 1]
                    b += cv.px[o + 2]
            n = SS * SS
            raw += bytes((r // n, g // n, b // n))
    comp = zlib.compress(bytes(raw), 6)

    def chunk(typ, data):
        c = struct.pack(">I", len(data)) + typ + data
        return c + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", comp)
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    cv = Canvas()
    draw_room(cv)
    draw_sofa(cv)
    draw_fluff(cv)
    draw_dog(cv)
    draw_bubble(cv)
    out = os.environ.get("OUTPUT_PATH", "/output/entry.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    size = write_png(out, cv)
    print(f"wrote {out}: {W}x{H}, {size} bytes")


if __name__ == "__main__":
    main()
