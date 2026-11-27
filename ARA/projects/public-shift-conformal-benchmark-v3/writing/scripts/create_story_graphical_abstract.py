#!/usr/bin/env python3
"""Create a text-controlled graphical abstract for the JBI manuscript."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "paper_jbi" / "figures" / "graphical_abstract_story_v1.png"
SOURCE_OUT = ROOT / "paper_jbi" / "figures" / "graphical_abstract_story_v1_source.png"

W, H = 3600, 1800


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = [
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/mnt/c/Windows/Fonts/arialbd.ttf" if bold else "/mnt/c/Windows/Fonts/arial.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


F_TITLE = font(70, True)
F_HEAD = font(58, True)
F_SUBHEAD = font(40, True)
F_BODY = font(34)
F_BODY_B = font(34, True)
F_SMALL = font(27)
F_SMALL_B = font(27, True)
F_CAPTION = font(35, True)
F_NUM = font(64, True)

COL = {
    "ink": (28, 39, 54),
    "muted": (89, 100, 116),
    "light": (248, 250, 252),
    "line": (202, 213, 225),
    "blue": (0, 114, 178),
    "blue_light": (219, 238, 255),
    "green": (0, 158, 115),
    "green_light": (219, 245, 237),
    "orange": (230, 159, 0),
    "orange_light": (255, 242, 214),
    "red": (213, 94, 0),
    "red_light": (255, 229, 218),
    "purple": (116, 76, 166),
    "purple_light": (239, 232, 250),
    "gray": (94, 100, 108),
    "gray_light": (241, 245, 249),
}


def text_bbox(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, fnt: ImageFont.FreeTypeFont):
    return draw.textbbox(xy, text, font=fnt)


def center_text(draw: ImageDraw.ImageDraw, box, text: str, fnt, fill=COL["ink"]):
    x0, y0, x1, y1 = box
    bb = text_bbox(draw, (0, 0), text, fnt)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    draw.text((x0 + (x1 - x0 - tw) / 2, y0 + (y1 - y0 - th) / 2 - bb[1]), text, font=fnt, fill=fill)


def fit_center(draw, y, text, max_width, size, fill=COL["ink"], bold=True):
    while size > 24:
        fnt = font(size, bold)
        bb = text_bbox(draw, (0, 0), text, fnt)
        if bb[2] - bb[0] <= max_width:
            center_text(draw, (0, y, W, y + size + 30), text, fnt, fill)
            return
        size -= 2
    center_text(draw, (0, y, W, y + size + 30), text, font(size, bold), fill)


def rounded(draw, box, radius, fill, outline=None, width=2):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def shadow_card(draw, box, outline_color, fill=(255, 255, 255)):
    x0, y0, x1, y1 = box
    for off, alpha in [(12, 28), (7, 20), (3, 14)]:
        draw.rounded_rectangle((x0 + off, y0 + off, x1 + off, y1 + off), 34, fill=(0, 0, 0, alpha))
    rounded(draw, box, 34, fill, outline_color, 5)


def arrow(draw, start, end, color=COL["muted"], width=12, head=34):
    x0, y0 = start
    x1, y1 = end
    draw.line((x0, y0, x1, y1), fill=color, width=width)
    ang = math.atan2(y1 - y0, x1 - x0)
    pts = [
        (x1, y1),
        (x1 - head * math.cos(ang - 0.45), y1 - head * math.sin(ang - 0.45)),
        (x1 - head * math.cos(ang + 0.45), y1 - head * math.sin(ang + 0.45)),
    ]
    draw.polygon(pts, fill=color)


def dashed_line(draw, xy, fill, width=5, dash=18, gap=14):
    x0, y0, x1, y1 = xy
    length = math.hypot(x1 - x0, y1 - y0)
    if length == 0:
        return
    dx, dy = (x1 - x0) / length, (y1 - y0) / length
    t = 0
    while t < length:
        t2 = min(t + dash, length)
        draw.line((x0 + dx * t, y0 + dy * t, x0 + dx * t2, y0 + dy * t2), fill=fill, width=width)
        t += dash + gap


def pill(draw, box, text, fill, outline, fnt=F_SMALL_B, text_fill=COL["ink"]):
    rounded(draw, box, 18, fill, outline, 3)
    center_text(draw, box, text, fnt, text_fill)


def draw_people(draw, cx, cy, color):
    draw.ellipse((cx - 36, cy - 70, cx + 36, cy + 2), fill=color)
    rounded(draw, (cx - 68, cy + 10, cx + 68, cy + 120), 45, color)
    draw.ellipse((cx - 105, cy - 25, cx - 57, cy + 23), fill=color)
    rounded(draw, (cx - 128, cy + 28, cx - 50, cy + 112), 34, color)
    draw.ellipse((cx + 57, cy - 25, cx + 105, cy + 23), fill=color)
    rounded(draw, (cx + 50, cy + 28, cx + 128, cy + 112), 34, color)


def draw_table_icon(draw, x, y, color):
    rounded(draw, (x, y, x + 150, y + 125), 10, (255, 255, 255), color, 6)
    draw.rectangle((x, y, x + 150, y + 35), fill=color)
    for i in range(1, 4):
        draw.line((x, y + 35 + i * 22, x + 150, y + 35 + i * 22), fill=color, width=3)
    for i in range(1, 4):
        draw.line((x + i * 37, y + 35, x + i * 37, y + 125), fill=color, width=3)


def draw_database_icon(draw, x, y, color):
    draw.ellipse((x, y, x + 150, y + 42), fill=color)
    draw.rectangle((x, y + 21, x + 150, y + 130), fill=color)
    draw.ellipse((x, y + 108, x + 150, y + 150), fill=color)
    for yy in (y + 54, y + 92):
        draw.arc((x, yy - 21, x + 150, yy + 21), 0, 180, fill=(255, 255, 255), width=4)


def draw_clipboard(draw, x, y, color):
    rounded(draw, (x, y + 22, x + 145, y + 170), 14, (255, 255, 255), color, 6)
    rounded(draw, (x + 42, y, x + 103, y + 46), 18, color)
    draw.line((x + 32, y + 78, x + 112, y + 78), fill=color, width=8)
    draw.line((x + 32, y + 112, x + 112, y + 112), fill=color, width=8)
    draw.line((x + 32, y + 146, x + 92, y + 146), fill=color, width=8)


def draw_bars(draw, x, y, w, h, values, colors, labels, ymin=0.84, ymax=0.92, target=0.90, target_label_pos="left"):
    rounded(draw, (x, y, x + w, y + h), 18, (255, 255, 255), COL["line"], 3)
    pad_l, pad_r, pad_t, pad_b = 88, 32, 46, 82
    cx0, cy0 = x + pad_l, y + pad_t
    cx1, cy1 = x + w - pad_r, y + h - pad_b
    draw.line((cx0, cy1, cx1, cy1), fill=COL["muted"], width=4)
    draw.line((cx0, cy0, cx0, cy1), fill=COL["muted"], width=4)

    def yy(v):
        return cy1 - (v - ymin) / (ymax - ymin) * (cy1 - cy0)

    target_y = yy(target)
    dashed_line(draw, (cx0, target_y, cx1, target_y), COL["orange"], width=5, dash=22, gap=12)
    target_text = "Target: 0.90"
    target_bb = text_bbox(draw, (0, 0), target_text, F_SMALL_B)
    if target_label_pos == "right":
        target_x = cx1 - (target_bb[2] - target_bb[0]) - 10
    else:
        target_x = cx0 + 10
    draw.text((target_x, cy0 + 12), target_text, font=F_SMALL_B, fill=COL["orange"])
    bar_w = 92
    gap = (cx1 - cx0 - len(values) * bar_w) / (len(values) + 1)
    for i, (v, c, lab) in enumerate(zip(values, colors, labels)):
        bx0 = int(cx0 + gap + i * (bar_w + gap))
        by = yy(v)
        rounded(draw, (bx0, by, bx0 + bar_w, cy1), 18, c, None, 0)
        center_text(draw, (bx0 - 38, cy1 + 10, bx0 + bar_w + 38, cy1 + 58), lab, F_SMALL, COL["ink"])
        center_text(draw, (bx0 - 50, by - 52, bx0 + bar_w + 50, by - 8), f"{v:.3f}", F_SMALL_B, c)


def draw_distribution(draw, box, color, label, threshold_color, threshold_x_frac):
    x0, y0, x1, y1 = box
    base_y = y1 - 35
    width = x1 - x0
    points = []
    for i in range(160):
        t = i / 159
        px = x0 + t * width
        val = math.exp(-((t - 0.55) ** 2) / 0.05)
        py = base_y - val * (y1 - y0 - 55)
        points.append((px, py))
    polygon = [(x0, base_y)] + points + [(x1, base_y)]
    draw.polygon(polygon, fill=color)
    draw.line(points, fill=threshold_color, width=5)
    tx = x0 + threshold_x_frac * width
    draw.line((tx, y0 + 18, tx, base_y + 8), fill=threshold_color, width=7)
    center_text(draw, (x0, y1 - 22, x1, y1 + 24), label, F_SMALL_B, COL["ink"])


def build() -> Image.Image:
    img = Image.new("RGB", (W, H), (255, 255, 255))
    draw = ImageDraw.Draw(img, "RGBA")

    # Soft background grid.
    for x in range(0, W, 80):
        draw.line((x, 0, x, H), fill=(226, 232, 240, 45), width=1)
    for y in range(0, H, 80):
        draw.line((0, y, W, y), fill=(226, 232, 240, 45), width=1)

    fit_center(
        draw,
        54,
        "Deployment shift breaks source conformal coverage; target recalibration repairs it",
        3320,
        70,
        COL["ink"],
        True,
    )
    center_text(
        draw,
        (0, 152, W, 220),
        "Public-health and clinical tabular benchmark for deployment-aware conformal prediction",
        F_SUBHEAD,
        COL["muted"],
    )

    cards = []
    x0, y0, cw, ch, gap = 115, 285, 795, 1210, 55
    outlines = [COL["red"], COL["blue"], COL["purple"], COL["green"]]
    for i in range(4):
        box = (x0 + i * (cw + gap), y0, x0 + i * (cw + gap) + cw, y0 + ch)
        cards.append(box)
        shadow_card(draw, box, outlines[i])
        if i < 3:
            arrow(draw, (box[2] + 10, y0 + ch // 2), (box[2] + gap - 8, y0 + ch // 2), COL["muted"], 15, 38)

    # Panel 1.
    x, y, x2, y2 = cards[0]
    center_text(draw, (x, y + 34, x2, y + 108), "Problem", F_HEAD, COL["red"])
    center_text(draw, (x + 30, y + 120, x2 - 30, y + 172), "Random split looks reliable,", F_BODY_B, COL["ink"])
    center_text(draw, (x + 30, y + 170, x2 - 30, y + 222), "but shifted deployment undercovers.", F_BODY_B, COL["red"])
    draw_people(draw, x + 210, y + 302, COL["blue"])
    draw_people(draw, x + 585, y + 302, COL["red"])
    center_text(draw, (x + 65, y + 552, x + 355, y + 602), "source data", F_SMALL_B, COL["blue"])
    center_text(draw, (x + 445, y + 552, x + 720, y + 602), "target deployment", F_SMALL_B, COL["red"])
    arrow(draw, (x + 356, y + 426), (x + 439, y + 426), COL["muted"], 12, 30)
    draw_bars(
        draw,
        x + 72,
        y + 665,
        cw - 144,
        420,
        [0.901, 0.862],
        [COL["blue"], COL["red"]],
        ["Random", "Shifted"],
        target_label_pos="right",
    )
    pill(draw, (x + 72, y + 1116, x2 - 72, y + 1184), "Source threshold no longer fits target scores", COL["red_light"], COL["red"], F_SMALL_B, COL["red"])

    # Panel 2.
    x, y, x2, y2 = cards[1]
    center_text(draw, (x, y + 34, x2, y + 108), "Benchmark", F_HEAD, COL["blue"])
    draw_table_icon(draw, x + 72, y + 170, COL["blue"])
    draw_clipboard(draw, x + 322, y + 144, COL["green"])
    draw_database_icon(draw, x + 582, y + 165, COL["purple"])
    for bx, label in [(x + 45, "BRFSS"), (x + 300, "NHANES"), (x + 565, "UCI")]:
        pill(draw, (bx, y + 348, bx + 185, y + 407), label, COL["gray_light"], COL["line"], F_SMALL_B)
    stats = [
        ("528,458", "records"),
        ("3", "public datasets"),
        ("12", "real shifts"),
        ("5", "seeds"),
    ]
    sx, sy = x + 82, y + 475
    for i, (num, lab) in enumerate(stats):
        yy = sy + i * 112
        draw.text((sx, yy), num, font=F_NUM if i == 0 else F_HEAD, fill=COL["blue"])
        draw.text((sx + 245, yy + 20), lab, font=F_BODY_B, fill=COL["ink"])
    center_text(draw, (x + 54, y + 950, x2 - 54, y + 1004), "Deployment-style partitions:", F_BODY_B, COL["ink"])
    labels = ["time", "region", "age", "obesity", "race", "admission"]
    for i, lab in enumerate(labels):
        row = i // 3
        col = i % 3
        bx = x + 69 + col * 220
        by = y + 1034 + row * 74
        pill(draw, (bx, by, bx + 185, by + 52), lab, COL["blue_light"], COL["blue"], F_SMALL_B, COL["blue"])

    # Panel 3.
    x, y, x2, y2 = cards[2]
    center_text(draw, (x, y + 34, x2, y + 108), "Solution", F_HEAD, COL["purple"])
    center_text(draw, (x + 40, y + 124, x2 - 40, y + 176), "Small labeled target set", F_BODY_B, COL["ink"])
    draw_clipboard(draw, x + 72, y + 230, COL["purple"])
    for i in range(4):
        bx = x + 280 + i * 108
        rounded(draw, (bx, y + 254, bx + 82, y + 340), 16, COL["purple_light"], COL["purple"], 4)
        center_text(draw, (bx, y + 265, bx + 82, y + 333), "Y", F_BODY_B, COL["purple"])
    center_text(draw, (x + 40, y + 418, x2 - 40, y + 470), "Recalibrate threshold", F_BODY_B, COL["purple"])
    draw_distribution(draw, (x + 82, y + 560, x + 347, y + 782), COL["red_light"], "source scores", COL["red"], 0.55)
    draw_distribution(draw, (x + 448, y + 560, x + 713, y + 782), COL["green_light"], "target scores", COL["green"], 0.72)
    arrow(draw, (x + 360, y + 664), (x + 432, y + 664), COL["muted"], 10, 26)
    pill(draw, (x + 72, y + 846, x2 - 72, y + 920), "Move conformal threshold to target domain", COL["purple_light"], COL["purple"], F_SMALL_B, COL["purple"])
    rounded(draw, (x + 72, y + 1000, x2 - 72, y + 1154), 28, COL["gray_light"], COL["line"], 3)
    center_text(draw, (x + 96, y + 1020, x2 - 96, y + 1072), "No model retraining required", F_BODY_B, COL["ink"])
    center_text(draw, (x + 96, y + 1078, x2 - 96, y + 1130), "Only the conformal cutoff is refreshed", F_SMALL_B, COL["muted"])

    # Panel 4.
    x, y, x2, y2 = cards[3]
    center_text(draw, (x, y + 34, x2, y + 108), "Result", F_HEAD, COL["green"])
    center_text(draw, (x + 42, y + 124, x2 - 42, y + 176), "Problem repaired at marginal coverage level", F_BODY_B, COL["green"])
    draw_bars(
        draw,
        x + 72,
        y + 215,
        cw - 144,
        392,
        [0.862, 0.901],
        [COL["red"], COL["green"]],
        ["Source", "Target"],
    )
    stats2 = [
        ("Coverage:", "0.901"),
        ("Class gap:", "0.010"),
    ]
    for i, (lab, val) in enumerate(stats2):
        yy = y + 668 + i * 118
        draw.text((x + 100, yy), lab, font=F_BODY_B, fill=COL["ink"])
        draw.text((x + 330, yy - 18), val, font=F_NUM, fill=COL["green"])
    # Check mark and release package.
    draw.line((x + 130, y + 938, x + 205, y + 1015, x + 350, y + 865), fill=COL["green"], width=24, joint="curve")
    rounded(draw, (x + 402, y + 865, x + 704, y + 1030), 24, COL["green_light"], COL["green"], 4)
    center_text(draw, (x + 420, y + 892, x + 686, y + 940), "Reusable", F_BODY_B, COL["green"])
    center_text(draw, (x + 420, y + 940, x + 686, y + 988), "GitHub release", F_BODY_B, COL["green"])
    rx, ry = x + 120, y + 1018
    rounded(draw, (rx, ry, x2 - 120, y + 1196), 24, COL["gray_light"], COL["line"], 3)
    rounded(draw, (rx + 40, ry + 28, rx + 155, ry + 98), 12, (255, 255, 255), COL["gray"], 4)
    for k in range(3):
        draw.line((rx + 60, ry + 47 + k * 16, rx + 134, ry + 47 + k * 16), fill=COL["gray"], width=5)
    draw.line((rx + 185, ry + 63, rx + 370, ry + 63), fill=COL["gray"], width=6)
    draw.line((rx + 342, ry + 40, rx + 380, ry + 63, rx + 342, ry + 86), fill=COL["gray"], width=6)
    draw_database_icon(draw, rx + 430, ry + 22, COL["gray"])

    # Bottom message.
    rounded(draw, (220, 1565, W - 220, 1708), 32, (255, 255, 255), COL["line"], 3)
    center_text(
        draw,
        (260, 1594, W - 260, 1686),
        "Core message: random-split reliability can hide deployment undercoverage; local target recalibration provides an auditable repair.",
        F_CAPTION,
        COL["ink"],
    )
    return img


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    img = build()
    img.save(SOURCE_OUT, dpi=(300, 300))
    img.save(OUT, optimize=True, dpi=(300, 300))
    print(OUT)
