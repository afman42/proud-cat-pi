"""Original wordless illustration. Python stdlib, 2x scanline rasterization."""
import math
import os
from pathlib import Path
import struct
import zlib

SCALE = 2
WIDTH = 1024 * SCALE
INK = '#663e30'
ORANGE = '#e99542'
DARK_ORANGE = '#bc612d'
CREAM = '#fff1d2'


def rgb(color):
    return tuple(bytes.fromhex(color.lstrip('#'))) if isinstance(color, str) else color


class Canvas:
    def __init__(self, color):
        self.rows = [bytearray(bytes(rgb(color)) * WIDTH) for _ in range(WIDTH)]
        self.tables = {}

    def span(self, y, left, right, color, alpha=255):
        left, right = max(0, left), min(WIDTH, right)
        if right <= left or not 0 <= y < WIDTH:
            return
        start, stop = left * 3, right * 3
        row = self.rows[y]
        if alpha == 255:
            row[start:stop] = bytes(color) * (right - left)
        else:
            key = color, alpha
            if key not in self.tables:
                self.tables[key] = [bytes((i * (255 - alpha) + c * alpha + 127) // 255
                                          for i in range(256)) for c in color]
            for channel, table in enumerate(self.tables[key]):
                row[start + channel:stop:3] = row[start + channel:stop:3].translate(table)

    def ellipse(self, x, y, rx, ry, color, alpha=255):
        x, y, rx, ry = [v * SCALE for v in (x, y, rx, ry)]
        color = rgb(color)
        for iy in range(max(0, math.ceil(y - ry - .5)), min(WIDTH, math.ceil(y + ry - .5))):
            dy = (iy + .5 - y) / ry
            dx = rx * math.sqrt(max(0, 1 - dy * dy))
            self.span(iy, math.ceil(x - dx - .5), math.ceil(x + dx - .5), color, alpha)

    def polygon(self, points, color, alpha=255):
        points = [(x * SCALE, y * SCALE) for x, y in points]
        color = rgb(color)
        edges = list(zip(points, points[1:] + points[:1]))
        for y in range(max(0, math.ceil(min(p[1] for p in points) - .5)),
                       min(WIDTH, math.ceil(max(p[1] for p in points) - .5))):
            py = y + .5
            hits = sorted(x1 + (py - y1) * (x2 - x1) / (y2 - y1)
                          for (x1, y1), (x2, y2) in edges
                          if (y1 <= py < y2) or (y2 <= py < y1))
            for left, right in zip(hits[::2], hits[1::2]):
                self.span(y, math.ceil(left - .5), math.ceil(right - .5), color, alpha)

    def line(self, points, width, color, alpha=255):
        radius = width / 2
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            distance = math.hypot(x2 - x1, y2 - y1)
            if distance:
                dx, dy = (y2 - y1) / distance * radius, (x1 - x2) / distance * radius
                self.polygon([(x1 + dx, y1 + dy), (x2 + dx, y2 + dy),
                              (x2 - dx, y2 - dy), (x1 - dx, y1 - dy)], color, alpha)
        for x, y in points:
            self.ellipse(x, y, radius, radius, color, alpha)

    def png(self):
        raw = bytearray(1024 * 3073)
        for y in range(1024):
            a, b = self.rows[y * 2:y * 2 + 2]
            offset = y * 3073 + 1
            # ponytail: fixed 2x RGB box filter; generalize only for other output sizes.
            for channel in range(3):
                raw[offset + channel:offset + 3072:3] = bytes(
                    (p + q + r + s + 2) // 4 for p, q, r, s in zip(
                        a[channel::6], a[channel + 3::6], b[channel::6], b[channel + 3::6]))

        def chunk(kind, data):
            return struct.pack('>I', len(data)) + kind + data + struct.pack(
                '>I', zlib.crc32(kind + data) & 0xffffffff)

        return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1024, 1024, 8, 2, 0, 0, 0))
                + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


C = Canvas('#f4e6cd')


def path(commands):
    """Flatten cubic Bezier segments in logical image coordinates."""
    points = []
    for command in commands:
        if command[0] == 'M':
            points.append((command[1], command[2]))
        elif command[0] == 'L':
            points.append((command[1], command[2]))
        elif command[0] == 'C':
            x0, y0 = points[-1]
            x1, y1, x2, y2, x3, y3 = command[1:]
            steps = max(8, math.ceil((math.hypot(x1 - x0, y1 - y0) + math.hypot(x2 - x1, y2 - y1)
                                      + math.hypot(x3 - x2, y3 - y2)) / 7))
            for i in range(1, steps + 1):
                t, u = i / steps, 1 - i / steps
                points.append((u ** 3 * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t ** 3 * x3,
                               u ** 3 * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t ** 3 * y3))
        else:
            raise ValueError('Unsupported drawing command')
    return points


def shape(commands, fill, stroke=INK, width=4, alpha=255):
    points = path(commands)
    C.polygon(points, fill, alpha)
    if stroke:
        C.line(points + points[:1], width, stroke, alpha)


def curve(commands, color=INK, width=4, alpha=255):
    C.line(path(commands), width, color, alpha)


def oval(x, y, rx, ry, fill, stroke=INK, width=4):
    C.ellipse(x, y, rx, ry, stroke)
    C.ellipse(x, y, rx - width, ry - width, fill)


def leaf(x, y, tx, ty, breadth, color='#70895a', vein=True):
    dx, dy = tx - x, ty - y
    length = math.hypot(dx, dy)
    nx, ny = -dy / length * breadth, dx / length * breadth
    shape([('M', x, y), ('C', x + dx * .22 + nx, y + dy * .22 + ny,
                         tx + nx * .65, ty + ny * .65, tx, ty),
           ('C', tx - nx * .8, ty - ny * .8, x + dx * .2 - nx, y + dy * .2 - ny, x, y)],
          color, '#536e49', 2)
    if vein:
        C.line([(x, y), (x + dx * .8, y + dy * .8)], 2, '#b6c58b')


def pawprint(x, y, size, angle=0, color='#67452f'):
    co, si = math.cos(angle), math.sin(angle)
    for px, py, rx, ry in [(0, 4, 7, 6), (-8, -5, 3.2, 4), (-2, -10, 3.4, 4),
                            (5, -9, 3.4, 4), (10, -3, 3, 3.8)]:
        C.ellipse(x + (px * co - py * si) * size, y + (px * si + py * co) * size,
                  rx * size, ry * size, color)


def sparkle(x, y, size, color='#fff8da'):
    C.polygon([(x, y - size), (x + size * .24, y - size * .24), (x + size, y),
               (x + size * .24, y + size * .24), (x, y + size),
               (x - size * .24, y + size * .24), (x - size, y), (x - size * .24, y - size * .24)], color)


def room():
    # Quiet two-tone wall and one broad band of sunshine.
    C.polygon([(0, 0), (0, 645), (1024, 645), (1024, 0)], '#f2e4c9')
    C.polygon([(93, 150), (275, 150), (900, 645), (520, 645)], '#fff4d8', 130)
    C.polygon([(0, 645), (1024, 645), (1024, 1024), (0, 1024)], '#cf9f6e')
    C.polygon([(80, 645), (470, 645), (906, 1024), (263, 1024)], '#efc58d', 105)
    C.polygon([(0, 639), (1024, 639), (1024, 663), (0, 663)], '#d4b78e')
    C.line([(0, 641), (1024, 641)], 4, '#b18b62')
    C.line([(0, 663), (1024, 663)], 3, '#b18b62')
    for y in (733, 840, 976):
        C.line([(0, y), (1024, y)], 2, '#b58759')
        C.line([(0, y + 3), (1024, y + 3)], 1.5, '#e3b783')
    for x, y, end in [(140, 663, 733), (660, 663, 733), (50, 733, 840), (920, 733, 840),
                       (162, 840, 976), (581, 976, 1024), (950, 976, 1024)]:
        C.line([(x, y), (x - 14, end)], 2, '#b58759')
    for x, y in [(73, 795), (970, 694), (75, 940), (482, 994), (951, 842)]:
        curve([('M', x - 28, y), ('C', x - 8, y - 4, x + 14, y + 4, x + 35, y)], '#b98e61', 1.8)
    # Small inset window, no marks or lettering.
    C.ellipse(147, 293, 95, 10, '#d8c6a3', 80)
    shape([('M', 69, 112), ('L', 229, 112), ('L', 229, 282), ('L', 69, 282)], '#c6d4bc', '#c2ac85', 12)
    C.polygon([(78, 121), (218, 121), (218, 272), (78, 272)], '#dce5d0')
    C.polygon([(79, 209), (139, 121), (177, 121), (80, 266)], '#f5f0d5', 170)
    C.line([(148, 120), (148, 274)], 8, '#e9d7b2')
    C.line([(77, 194), (221, 194)], 8, '#e9d7b2')
    C.line([(63, 286), (237, 286)], 13, '#b69a73')
    C.line([(65, 282), (236, 282)], 7, '#f6e7c5')
    # One safe little plant, tucked high on a shelf.
    C.ellipse(820, 336, 102, 13, '#ccb996', 100)
    C.polygon([(720, 314), (934, 314), (934, 330), (720, 330)], '#b28d65')
    C.polygon([(720, 311), (934, 311), (934, 318), (720, 318)], '#d6b58b')
    C.line([(745, 332), (763, 355), (780, 332)], 4, '#b59b76')
    C.line([(882, 332), (900, 355), (917, 332)], 4, '#b59b76')
    C.line([(827, 268), (829, 201)], 4, '#70815b')
    leaf(829, 242, 792, 212, 14)
    leaf(828, 219, 854, 180, 14, '#89a16c')
    leaf(829, 259, 868, 228, 15)
    shape([('M', 795, 267), ('L', 859, 267), ('L', 851, 307),
           ('C', 836, 315, 814, 315, 803, 307)], '#9baa81', '#7a8966', 3)
    C.ellipse(827, 268, 32, 7, '#c3c9a3')
    for x, y, r in [(294, 145, 2.4), (551, 262, 2), (598, 410, 2.7), (206, 368, 2), (628, 578, 2)]:
        C.ellipse(x, y, r, r, '#fff8e3')


def rug():
    C.ellipse(365, 889, 286, 74, '#805c3e', 45)
    C.ellipse(356, 872, 291, 73, '#8d9670')
    C.ellipse(356, 869, 279, 65, '#b2b28a')
    C.ellipse(356, 868, 260, 55, '#a2a67e')
    for i in range(28):
        x = 94 + i * 19
        y = 873 + 59 * math.sqrt(max(0, 1 - ((x - 356) / 285) ** 2))
        C.line([(x, y), (x - 3, y + 8)], 2, '#d0c69e')
    C.ellipse(362, 858, 182, 32, '#535239', 80)


def cat():
    # Pear-shaped upright body. Cream bib broad, chin held high.
    shape([('M', 293, 438), ('C', 275, 487, 235, 539, 218, 627),
           ('C', 194, 730, 185, 802, 219, 840),
           ('C', 275, 882, 458, 884, 504, 838),
           ('C', 538, 795, 508, 672, 485, 604),
           ('C', 467, 535, 443, 482, 431, 439)], ORANGE, INK, 6)
    shape([('M', 430, 466), ('C', 442, 570, 493, 661, 488, 777),
           ('C', 485, 822, 465, 838, 439, 850), ('C', 473, 857, 497, 844, 506, 823),
           ('C', 527, 754, 485, 591, 466, 546)], '#d97b36', None)
    shape([('M', 295, 465), ('C', 280, 492, 270, 539, 277, 582),
           ('C', 285, 634, 312, 668, 325, 730), ('L', 415, 738),
           ('C', 412, 650, 462, 593, 450, 538), ('L', 429, 465)], '#ffe9bd', None)
    shape([('M', 299, 476), ('C', 287, 518, 291, 555, 310, 579),
           ('L', 320, 565), ('L', 330, 591), ('L', 343, 575),
           ('L', 359, 600), ('L', 375, 578), ('L', 394, 589),
           ('C', 416, 561, 428, 528, 425, 481)], CREAM, None)
    # Strong silhouette tabby markings on the haunches.
    for commands in [
        [('M', 232, 609), ('C', 251, 605, 271, 614, 280, 635), ('C', 256, 630, 238, 634, 226, 632)],
        [('M', 218, 659), ('C', 243, 652, 265, 666, 275, 689), ('C', 247, 679, 229, 686, 214, 683)],
        [('M', 208, 717), ('C', 234, 711, 253, 722, 267, 744), ('C', 238, 736, 222, 743, 206, 741)],
        [('M', 480, 612), ('C', 459, 613, 445, 628, 444, 645), ('C', 463, 636, 476, 638, 489, 637)],
        [('M', 495, 666), ('C', 472, 670, 455, 683, 454, 702), ('C', 476, 689, 488, 692, 502, 691)]]:
        shape(commands, DARK_ORANGE, None)
    oval(259, 814, 57, 42, '#e3984b', INK, 4)
    oval(463, 816, 55, 41, '#d98438', INK, 4)
    # Prim, parallel front legs with rounded cream paws.
    shape([('M', 292, 626), ('C', 288, 695, 293, 764, 288, 813),
           ('C', 270, 817, 268, 849, 289, 856), ('C', 306, 864, 344, 861, 349, 845),
           ('L', 349, 665)], '#f4af5e', INK, 4)
    shape([('M', 380, 663), ('L', 376, 831), ('C', 367, 853, 386, 862, 417, 859),
           ('C', 449, 860, 455, 830, 435, 815), ('C', 430, 744, 441, 684, 428, 626)], '#f4af5e', INK, 4)
    shape([('M', 291, 808), ('C', 308, 815, 330, 810, 348, 809), ('L', 348, 841),
           ('C', 341, 866, 279, 861, 277, 839), ('C', 277, 823, 281, 815, 291, 808)], CREAM, None)
    shape([('M', 380, 807), ('C', 399, 812, 420, 814, 434, 808),
           ('C', 466, 839, 440, 865, 392, 856), ('C', 377, 851, 373, 833, 380, 807)], CREAM, None)
    for x in (297, 319, 396, 420):
        curve([('M', x, 840), ('C', x - 3, 832, x - 1, 827, x + 1, 824)], '#b98c63', 2.5)
    # One suspicious dirty mitten; not another prop held in the air.
    shape([('M', 414, 810), ('L', 421, 817), ('L', 431, 814), ('L', 435, 823),
           ('L', 441, 831), ('L', 428, 839), ('L', 413, 833), ('L', 405, 821)], '#835535', None)
    C.ellipse(402, 841, 3, 2, '#95673e')
    # Tail curls across the feet into a tidy royal cushion.
    tail = [('M', 477, 790), ('C', 535, 849, 484, 888, 386, 887),
            ('C', 308, 889, 232, 882, 209, 857), ('C', 190, 838, 209, 821, 226, 832),
            ('C', 250, 850, 314, 854, 382, 851), ('C', 445, 853, 466, 844, 457, 827)]
    shape(tail, ORANGE, INK, 5)
    for x, y in [(287, 855), (345, 859), (408, 858)]:
        shape([('M', x, y), ('C', x + 6, y + 10, x + 5, y + 22, x + 2, y + 30),
               ('L', x + 17, y + 30), ('C', x + 24, y + 16, x + 21, y + 6, x + 16, y)], DARK_ORANGE, None)
    shape([('M', 218, 828), ('C', 201, 823, 194, 842, 207, 855),
           ('L', 224, 864), ('L', 238, 853), ('L', 227, 845), ('L', 234, 836)], '#8e5c38', None)
    C.ellipse(225, 838, 3, 2, '#b48c5c')
    # Tall relaxed ears, broad head, lifted muzzle.
    shape([('M', 241, 310), ('C', 228, 275, 220, 225, 230, 198),
           ('C', 256, 199, 287, 224, 308, 249),
           ('C', 340, 236, 393, 236, 419, 248),
           ('C', 440, 219, 467, 197, 491, 199),
           ('C', 501, 231, 491, 279, 477, 309),
           ('C', 512, 350, 513, 398, 487, 437),
           ('L', 501, 437), ('L', 476, 457), ('L', 481, 464),
           ('C', 447, 492, 400, 508, 359, 502),
           ('C', 305, 506, 267, 488, 238, 463),
           ('L', 243, 453), ('L', 221, 436), ('L', 237, 433),
           ('C', 208, 394, 211, 343, 241, 310)], ORANGE, INK, 6)
    shape([('M', 242, 222), ('C', 243, 249, 246, 272, 253, 290),
           ('L', 285, 262), ('C', 268, 240, 252, 228, 242, 222)], '#d38b78', None)
    shape([('M', 478, 222), ('C', 460, 232, 447, 245, 439, 263),
           ('L', 469, 289), ('C', 477, 263, 481, 239, 478, 222)], '#d38b78', None)
    curve([('M', 247, 236), ('C', 249, 253, 251, 265, 256, 273)], '#edb596', 4)
    curve([('M', 472, 236), ('C', 471, 252, 468, 264, 464, 272)], '#edb596', 4)
    # Forehead tabby marks form fur, not letters or symbols.
    shape([('M', 320, 248), ('C', 316, 271, 325, 292, 340, 305),
           ('C', 337, 282, 339, 261, 340, 242)], DARK_ORANGE, None)
    shape([('M', 352, 240), ('C', 346, 264, 350, 284, 360, 294),
           ('C', 373, 279, 375, 255, 371, 240)], DARK_ORANGE, None)
    shape([('M', 385, 241), ('C', 381, 269, 383, 289, 378, 305),
           ('C', 399, 288, 407, 263, 402, 245)], DARK_ORANGE, None)
    for commands in [
        [('M', 222, 350), ('C', 249, 350, 263, 357, 274, 371), ('C', 253, 369, 236, 371, 220, 367)],
        [('M', 222, 389), ('C', 245, 385, 261, 389, 274, 399), ('C', 256, 402, 239, 409, 228, 406)],
        [('M', 500, 350), ('C', 475, 350, 460, 360, 450, 371), ('C', 472, 368, 488, 372, 502, 367)],
        [('M', 500, 389), ('C', 476, 385, 460, 390, 451, 399), ('C', 470, 403, 483, 408, 494, 406)]]:
        shape(commands, DARK_ORANGE, None)
    # Face: tiny smile, relaxed closed eyes, cheeks and clean lifted chin.
    shape([('M', 287, 400), ('C', 303, 375, 335, 382, 358, 391),
           ('C', 381, 380, 416, 381, 431, 400),
           ('C', 451, 422, 428, 456, 399, 460),
           ('C', 382, 489, 334, 487, 320, 462),
           ('C', 287, 459, 266, 423, 287, 400)], CREAM, None)
    C.ellipse(277, 391, 20, 11, '#e78c6f', 150)
    C.ellipse(444, 391, 20, 11, '#e78c6f', 150)
    curve([('M', 277, 352), ('C', 293, 340, 314, 341, 331, 351)], INK, 5)
    curve([('M', 390, 351), ('C', 408, 341, 430, 342, 445, 353)], INK, 5)
    curve([('M', 286, 335), ('C', 301, 328, 315, 330, 324, 333)], '#f9c778', 6)
    curve([('M', 399, 333), ('C', 413, 328, 429, 330, 438, 336)], '#f9c778', 6)
    shape([('M', 348, 396), ('C', 352, 391, 368, 391, 374, 397),
           ('C', 372, 403, 365, 408, 360, 408), ('C', 355, 407, 351, 403, 348, 396)], '#b66d60', INK, 2.5)
    C.ellipse(356, 396, 4, 1.5, '#efb8a0')
    curve([('M', 360, 408), ('L', 360, 422), ('C', 349, 438, 335, 432, 329, 426)], INK, 3.5)
    curve([('M', 360, 422), ('C', 370, 437, 388, 430, 394, 423)], INK, 3.5)
    curve([('M', 346, 461), ('C', 355, 466, 373, 466, 382, 459)], '#d6b48a', 3)
    for x, y in [(304, 408), (317, 417), (303, 425), (402, 407), (414, 417), (400, 426)]:
        C.ellipse(x, y, 2, 2, '#a78462')
    for commands in [
        [('M', 301, 416), ('C', 268, 405, 244, 402, 218, 405)],
        [('M', 298, 430), ('C', 268, 428, 242, 433, 216, 442)],
        [('M', 306, 441), ('C', 276, 447, 257, 460, 242, 470)],
        [('M', 419, 416), ('C', 449, 404, 474, 402, 505, 404)],
        [('M', 422, 430), ('C', 454, 429, 478, 435, 505, 445)],
        [('M', 414, 441), ('C', 444, 449, 466, 461, 479, 473)]]:
        curve(commands, '#76513b', 2.3)
    # Larger single leaf clears the ear tips and reads as a little crown.
    leaf(361, 245, 401, 184, 20, '#81994f')
    curve([('M', 360, 250), ('C', 357, 238, 367, 226, 373, 222)], '#536d3e', 3.5)
    C.line([(376, 223), (375, 208)], 2, '#bdcc83')
    C.line([(385, 210), (397, 204)], 2, '#bdcc83')
    sparkle(534, 476, 15)
    sparkle(517, 506, 7)


def crime_scene():
    # One generous irregular fan of soil, separate from coffee puddle.
    C.ellipse(757, 836, 195, 41, '#85603e', 45)
    shape([('M', 721, 751), ('C', 677, 767, 693, 793, 649, 806),
           ('C', 624, 812, 620, 840, 583, 840), ('L', 565, 856),
           ('C', 604, 859, 608, 884, 652, 879),
           ('C', 676, 898, 716, 878, 743, 887),
           ('C', 786, 887, 807, 857, 835, 845),
           ('C', 852, 808, 790, 771, 768, 761)], '#795033', '#67442e', 3)
    shape([('M', 704, 786), ('C', 683, 810, 654, 820, 648, 848),
           ('C', 676, 834, 706, 850, 742, 830), ('C', 771, 816, 764, 792, 736, 777)], '#91633d', None)
    # Uprooted plant trails out of the pot. All foliage connected to stems.
    for commands in [
        [('M', 725, 804), ('C', 778, 844, 825, 851, 865, 856), ('C', 905, 862, 927, 847, 948, 831)],
        [('M', 788, 837), ('C', 816, 806, 858, 791, 898, 792)],
        [('M', 851, 855), ('C', 868, 894, 912, 902, 941, 886)],
        [('M', 811, 846), ('C', 822, 879, 808, 891, 793, 902)]]:
        curve(commands, '#607046', 5)
    leaf(814, 846, 828, 784, 19, '#718950')
    leaf(845, 852, 900, 823, 21, '#8d9c5a')
    leaf(879, 854, 927, 868, 18, '#6d8551')
    leaf(849, 806, 883, 767, 16, '#91a368')
    leaf(818, 874, 774, 882, 16, '#8b9c61')
    leaf(888, 891, 915, 916, 16, '#839357')
    # Fine dangling roots at soil end.
    for commands in [
        [('M', 749, 819), ('C', 731, 818, 721, 837, 700, 831)],
        [('M', 746, 816), ('C', 725, 806, 708, 811, 690, 803)],
        [('M', 748, 821), ('C', 743, 841, 721, 850, 712, 855)],
        [('M', 727, 832), ('L', 720, 841), ('L', 708, 841)],
        [('M', 720, 812), ('L', 714, 819), ('L', 704, 818)]]:
        curve(commands, '#c1a078', 2.5)
    # Drooping flower, visibly connected and bent under its own weight.
    curve([('M', 898, 792), ('C', 926, 782, 943, 787, 947, 808)], '#667a48', 4)
    for x, y, rx, ry in [(934, 815, 12, 9), (945, 825, 9, 13), (957, 818, 12, 9), (951, 808, 8, 11)]:
        oval(x, y, rx, ry, '#dda18c', '#b47d68', 2)
    C.ellipse(946, 815, 6, 6, '#e9be67')
    # Short tapered side-lying pot; mouth faces cat, base points upper right.
    C.ellipse(794, 778, 120, 24, '#473226', 50)
    shape([('M', 694, 716), ('L', 832, 674),
           ('C', 862, 681, 887, 723, 879, 750), ('L', 747, 816),
           ('C', 763, 776, 733, 724, 694, 716)], '#be6546', INK, 5)
    shape([('M', 722, 725), ('L', 840, 690), ('C', 854, 698, 865, 717, 865, 729),
           ('L', 752, 784), ('C', 752, 760, 739, 736, 722, 725)], '#d4865e', None)
    curve([('M', 755, 806), ('L', 874, 748)], '#a85038', 8)
    curve([('M', 753, 736), ('L', 840, 705)], '#e5a178', 4)
    # The flared rim is a diagonal ellipse built in a local basis.
    def pot_ellipse(rx, ry, fill, stroke=None, width=3):
        points = [(715 + math.cos(t) * rx * .90 + math.sin(t) * ry * .44,
                   765 - math.cos(t) * rx * .44 + math.sin(t) * ry * .90)
                  for t in [i * math.tau / 80 for i in range(80)]]
        C.polygon(points, fill)
        if stroke:
            C.line(points + points[:1], width, stroke)
    pot_ellipse(40, 65, '#dc9270', INK, 5)
    pot_ellipse(30, 54, '#794630', '#a75438', 4)
    pot_ellipse(24, 46, '#51382a')
    # Soil blocks lower mouth edge to make tipping unmistakable.
    shape([('M', 697, 789), ('C', 721, 773, 739, 794, 747, 812),
           ('C', 719, 830, 684, 817, 672, 824)], '#795033', None)
    # Jagged crack and small fallen shard, no graphic symbols.
    C.line([(814, 681), (805, 706), (819, 719), (808, 741), (824, 751), (818, 775)], 3, '#763f2f')
    C.line([(819, 719), (838, 718), (846, 705)], 2, '#763f2f')
    shape([('M', 857, 808), ('L', 877, 785), ('L', 890, 804), ('L', 879, 818)], '#c97650', INK, 3)
    C.line([(859, 808), (878, 795)], 3, '#e2a074')
    # Soil clumps and warm pebbles. Deterministic, not random visual noise.
    for x, y, r in [(593, 815, 6), (614, 869, 8), (647, 893, 5), (684, 863, 9),
                     (763, 881, 6), (799, 864, 5), (730, 850, 5), (658, 824, 5),
                     (566, 887, 5), (602, 912, 3), (833, 837, 4), (675, 842, 4), (710, 790, 5)]:
        C.ellipse(x, y, r * 1.4, r, '#513b2c')
        C.ellipse(x - 1, y - 2, r * .65, r * .4, '#aa7c4c')
    for i in range(33):
        x = 621 + (i * 47 % 160)
        y = 809 + (i * 29 % 66)
        C.ellipse(x, y, 1.8, 1.4, '#c09a65')
    # Dirt tracks lead from the spill to the immaculate-looking sitter.
    for x, y, size, angle in [(619, 823, 1.0, -.7), (582, 794, .92, -.6),
                                (548, 807, .85, -.5), (519, 776, .8, -.7)]:
        pawprint(x, y, size, angle)
    # A distinct glossy coffee puddle, lower and darker than the dry soil.
    shape([('M', 807, 916), ('C', 775, 895, 754, 912, 726, 906),
           ('C', 698, 898, 682, 913, 697, 924), ('C', 666, 934, 649, 920, 632, 933),
           ('C', 606, 954, 638, 979, 682, 975), ('C', 701, 995, 754, 981, 778, 982),
           ('C', 818, 982, 848, 959, 831, 939)], '#563829', '#6d422b', 3)
    shape([('M', 653, 943), ('C', 665, 931, 691, 943, 713, 928),
           ('C', 737, 915, 776, 924, 800, 928), ('C', 773, 938, 756, 934, 739, 944),
           ('C', 708, 953, 682, 944, 663, 953)], '#96643e', None)
    curve([('M', 642, 959), ('C', 656, 970, 680, 971, 692, 967)], '#c69a65', 3)
    curve([('M', 717, 975), ('C', 741, 976, 757, 971, 771, 970)], '#b78754', 2)
    for x, y, rx, ry in [(611, 955, 8, 5), (670, 992, 7, 3), (755, 998, 5, 3), (805, 991, 9, 4),
                         (722, 896, 5, 3), (681, 910, 4, 3)]:
        C.ellipse(x, y, rx, ry, '#69462e')
    # Handle behind the ceramic cup, large open loop for instant readability.
    curve([('M', 850, 874), ('C', 873, 837, 920, 846, 916, 875),
           ('C', 913, 901, 886, 909, 866, 896)], INK, 21)
    curve([('M', 850, 874), ('C', 873, 837, 920, 846, 916, 875),
           ('C', 913, 901, 886, 909, 866, 896)], '#e6e9d4', 13)
    shape([('M', 791, 873), ('L', 858, 851), ('C', 882, 851, 911, 897, 896, 915),
           ('L', 828, 950), ('C', 838, 923, 811, 878, 791, 873)], '#eaf0d9', INK, 5)
    shape([('M', 846, 873), ('L', 872, 864), ('C', 888, 876, 895, 895, 891, 906),
           ('L', 841, 930), ('C', 847, 909, 844, 887, 835, 877)], '#b7c5ac', None)
    curve([('M', 849, 869), ('L', 862, 865)], '#ffffff', 5)
    # Oval lip, rotated to match the cup body.
    points = [(804 + math.cos(t) * 30 * .90 + math.sin(t) * 44 * .44,
               912 - math.cos(t) * 30 * .44 + math.sin(t) * 44 * .90)
              for t in [i * math.tau / 72 for i in range(72)]]
    C.polygon(points, '#fbf5db')
    C.line(points + points[:1], 5, INK)
    inner = [(804 + (x - 804) * .76, 912 + (y - 912) * .80) for x, y in points]
    C.polygon(inner, '#9a9f85')
    inner2 = [(804 + (x - 804) * .60, 914 + (y - 912) * .65) for x, y in points]
    C.polygon(inner2, '#63432f')
    curve([('M', 793, 936), ('C', 796, 946, 783, 948, 777, 951)], '#63432f', 9)
    # A small flung spoon, metal bowl and wooden-floor contact shadow.
    C.line([(918, 954), (961, 923)], 12, '#8b6746', 70)
    C.line([(916, 949), (956, 920)], 9, INK)
    C.line([(916, 947), (956, 918)], 5, '#d9dbca')
    oval(908, 954, 15, 10, '#b4bfb7', INK, 2)
    C.ellipse(905, 952, 7, 4, '#f0eedc')
    # A fallen leaf visually echoes the cat's leafy crown.
    leaf(557, 949, 589, 931, 10, '#89975d')


def main():
    room()
    rug()
    cat()
    crime_scene()
    output = Path(os.environ.get('MAKEFUN_OUTPUT_DIR', '/output'))
    output.mkdir(parents=True, exist_ok=True)
    target = output / 'entry.png'
    target.write_bytes(C.png())
    target.chmod(0o644)


if __name__ == '__main__':
    main()
