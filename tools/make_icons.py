"""Draws the icons of the five Actorsmith Studio programs as one family.

    python tools/make_icons.py              icons/<program>.png (256 px), .ico (16-256 px) and icons/preview.png
    python tools/make_icons.py --install    also copies each icon to where its program reads it

One family: the same rounded tile, the same light from the top left (a diagonal gradient and a soft sheen), the same
white artwork with one stroke weight and round ends, a soft shadow under it. Each tile has its own colour and its
own picture of what the program does:

    studio   flow: three steps joined by a curve, ending in a play button
    vivo     video camera with a figure in its frame
    lissom   a jittery line that turns into a smooth curve
    autorig  a skeleton: bones and joints
    ocr      a small skeleton handing its pose over (arrow) to a bigger figure

Needs Pillow. Everything is drawn at 1024 px and scaled down, so the small sizes stay clean.
"""
from __future__ import annotations

import math
import os
import shutil
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORKSPACE = os.path.dirname(ROOT)
S = 1024  # drawing size
LOGO_SIZES = (22, 28, 33, 39, 44, 55, 66)  # the header logo of a tkinter program without Pillow, per display scaling
W = 0.072  # stroke weight, as a fraction of the tile

# tile colours: top-left light, bottom-right deep. Same lightness and saturation steps for all five.
COLOURS = {
    "studio": ("#3d9bff", "#0058c8"),
    "vivo": ("#2fd0b8", "#0b8f86"),
    "lissom": ("#a17bff", "#5f35d0"),
    "autorig": ("#ffa64a", "#e0620e"),
    "ocr": ("#52d27a", "#14894a"),
}
NAMES = {"studio": "Actorsmith Studio", "vivo": "Vivo VideoMocap", "lissom": "Lissom Motion Refine",
         "autorig": "Rigsmith AutoRig", "ocr": "One Click Retarget"}
INSTALL = {
    "studio": [("ActorsmithStudio/studio/assets/icon.png", "png"), ("ActorsmithStudio/studio/assets/icon.ico", "ico")],
    "vivo": [("Vivo_VideoMocap/vivo_mocap/assets/icon.png", "png"), ("Vivo_VideoMocap/vivo_mocap/assets/icon.ico", "ico")],
    "lissom": [("모션데이터 보정/mocap_refine/icon.ico", "ico")],
    "autorig": [("AutoRig/autorig.ico", "ico"), ("AutoRig/autorig_logo.png", "logo.png")],
    "ocr": [("OneClickRetargetStandalone/oneclickretarget/assets/icon.png", "png"),
            ("OneClickRetargetStandalone/oneclickretarget/assets/icon.ico", "ico")],
}


def hex_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def P(x: float, y: float) -> tuple[float, float]:
    return x * S, y * S


# ------------------------------------------------------------------------------------------------- tile

def tile(colours: tuple[str, str]) -> Image.Image:
    """The rounded tile with a diagonal gradient and a soft sheen on its upper half."""
    top, bottom = (hex_rgb(c) for c in colours)
    grad = Image.new("RGB", (S, S))
    px = grad.load()
    for y in range(S):
        for x in range(S):
            t = min(1.0, max(0.0, (x * 0.45 + y * 0.85) / (S * 1.3)))
            t = t * t * (3 - 2 * t)  # ease
            px[x, y] = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
    mask = Image.new("L", (S, S), 0)
    inset = int(0.04 * S)
    ImageDraw.Draw(mask).rounded_rectangle([inset, inset, S - inset, S - inset], radius=int(0.225 * S), fill=255)
    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    out.paste(grad, (0, 0), mask)
    # sheen: a soft white ellipse on the upper part, clipped to the tile
    sheen = Image.new("L", (S, S), 0)
    ImageDraw.Draw(sheen).ellipse([-0.25 * S, -0.75 * S, 1.25 * S, 0.48 * S], fill=46)
    sheen = sheen.filter(ImageFilter.GaussianBlur(S * 0.03))
    sheen = ImageChops.multiply(sheen, mask)
    white = Image.new("RGBA", (S, S), (255, 255, 255, 255))
    out = Image.composite(white, out, sheen).convert("RGBA")
    out.putalpha(mask)
    # a thin lighter rim at the top edge
    rim = Image.new("L", (S, S), 0)
    ImageDraw.Draw(rim).rounded_rectangle([inset, inset, S - inset, S - inset], radius=int(0.225 * S), outline=60,
                                          width=int(0.008 * S))
    rim = ImageChops.multiply(rim, Image.linear_gradient("L").rotate(180).resize((S, S)))
    out = Image.composite(Image.new("RGBA", (S, S), (255, 255, 255, 255)), out, rim)
    out.putalpha(mask)
    return out


def with_artwork(base: Image.Image, art: Image.Image) -> Image.Image:
    """Puts the white artwork (an L mask) on the tile with a soft shadow below it."""
    shadow = art.filter(ImageFilter.GaussianBlur(S * 0.018)).point(lambda v: int(v * 0.32))
    shadow = ImageChops.offset(shadow, 0, int(S * 0.018))
    dark = Image.new("RGBA", (S, S), (0, 20, 40, 255))
    out = Image.composite(dark, base, shadow)
    out = Image.composite(Image.new("RGBA", (S, S), (255, 255, 255, 255)), out, art)
    out.putalpha(base.getchannel("A"))
    return out


# ------------------------------------------------------------------------------------------------- pen

class Pen:
    """Draws the white artwork into an L mask: lines with round ends, rings, dots, smooth curves."""

    def __init__(self):
        self.img = Image.new("L", (S, S), 0)
        self.d = ImageDraw.Draw(self.img)

    def line(self, pts, w=W, alpha=255):
        pts = [P(*p) for p in pts]
        width = int(w * S)
        self.d.line(pts, fill=alpha, width=width, joint="curve")
        for x, y in (pts[0], pts[-1]):
            r = width / 2
            self.d.ellipse([x - r, y - r, x + r, y + r], fill=alpha)

    def curve(self, pts, w=W, alpha=255, steps=120):
        """A Catmull-Rom curve through pts."""
        pts = [pts[0]] + list(pts) + [pts[-1]]
        out = []
        for i in range(1, len(pts) - 2):
            p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
            for k in range(steps):
                t = k / steps
                out.append(tuple(0.5 * ((2 * p1[j]) + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t * t
                                        + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t ** 3) for j in range(2)))
        out.append(pts[-2])
        self.line(out, w, alpha)

    def dot(self, c, r, alpha=255):
        x, y = P(*c)
        r *= S
        self.d.ellipse([x - r, y - r, x + r, y + r], fill=alpha)

    def ring(self, c, r, w=W, alpha=255):
        x, y = P(*c)
        r *= S
        self.d.ellipse([x - r, y - r, x + r, y + r], outline=alpha, width=int(w * S))

    def cut(self, draw_fn):
        """Erase: draw_fn gets an ImageDraw on which fill=255 removes artwork."""
        hole = Image.new("L", (S, S), 0)
        draw_fn(ImageDraw.Draw(hole))
        self.img = ImageChops.subtract(self.img, hole)
        self.d = ImageDraw.Draw(self.img)

    def polygon(self, pts, alpha=255):
        self.d.polygon([P(*p) for p in pts], fill=alpha)

    def rounded(self, box, r, alpha=255):
        self.d.rounded_rectangle([*P(box[0], box[1]), *P(box[2], box[3])], radius=int(r * S), fill=alpha)


# ---------------------------------------------------------------------------------------------- artwork

def art_studio() -> Image.Image:
    """Flow: a small step, a ring, then a big play button, joined by one smooth curve."""
    p = Pen()
    p.curve([(0.24, 0.72), (0.38, 0.66), (0.46, 0.50), (0.56, 0.40), (0.66, 0.36)], w=0.05)
    p.dot((0.24, 0.72), 0.075)
    p.ring((0.45, 0.52), 0.07, w=0.05)
    p.cut(lambda d: d.ellipse([*P(0.45 - 0.045, 0.52 - 0.045), *P(0.45 + 0.045, 0.52 + 0.045)], fill=255))
    p.ring((0.45, 0.52), 0.07, w=0.05)
    p.dot((0.68, 0.34), 0.15)
    p.cut(lambda d: d.polygon([P(0.645, 0.27), P(0.645, 0.41), P(0.755, 0.34)], fill=255))
    return p.img


def art_vivo() -> Image.Image:
    """A video camera; a figure stands in its body, cut out of the white."""
    p = Pen()
    p.rounded((0.16, 0.30, 0.66, 0.72), 0.085)
    p.polygon([(0.69, 0.45), (0.85, 0.35), (0.85, 0.67), (0.69, 0.57)])
    p.rounded((0.66, 0.44, 0.72, 0.58), 0.0)
    fig = W * 0.62
    def figure(d):
        w = int(fig * S)
        def seg(a, b):
            d.line([P(*a), P(*b)], fill=255, width=w)
            for q in (a, b):
                x, y = P(*q)
                d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=255)
        x, y = P(0.41, 0.405)
        r = 0.045 * S
        d.ellipse([x - r, y - r, x + r, y + r], fill=255)
        seg((0.41, 0.47), (0.40, 0.58))            # body
        seg((0.41, 0.49), (0.31, 0.44))            # arm up
        seg((0.41, 0.49), (0.50, 0.54))            # arm
        seg((0.40, 0.58), (0.33, 0.66))            # leg
        seg((0.40, 0.58), (0.47, 0.65))            # leg
    p.cut(figure)
    return p.img


def art_lissom() -> Image.Image:
    """A jittery line on the left becomes one smooth curve on the right."""
    p = Pen()
    jag = [(0.15, 0.56), (0.20, 0.47), (0.24, 0.61), (0.29, 0.44), (0.33, 0.60), (0.37, 0.48), (0.41, 0.55)]
    p.line(jag, w=0.035, alpha=150)
    p.curve([(0.41, 0.55), (0.52, 0.62), (0.62, 0.52), (0.72, 0.36), (0.84, 0.34)], w=0.075)
    p.dot((0.84, 0.34), 0.06)
    # two faint motion ticks below the smooth part
    p.line([(0.54, 0.75), (0.70, 0.75)], w=0.03, alpha=110)
    p.line([(0.60, 0.82), (0.80, 0.82)], w=0.03, alpha=80)
    return p.img


def art_autorig() -> Image.Image:
    """A skeleton in A-pose: bones, a joint ring at each elbow and knee, round hands and feet."""
    p = Pen()
    w = 0.05
    head, neck, pelvis = (0.50, 0.22), (0.50, 0.335), (0.50, 0.55)
    ls, rs = (0.39, 0.35), (0.61, 0.35)
    le, re = (0.31, 0.47), (0.69, 0.47)
    lh, rh = (0.25, 0.60), (0.75, 0.60)
    lp, rp = (0.44, 0.565), (0.56, 0.565)
    lk, rk = (0.42, 0.69), (0.58, 0.69)
    lf, rf = (0.41, 0.82), (0.59, 0.82)
    for a, b in ((neck, pelvis), (ls, rs), (ls, le), (le, lh), (rs, re), (re, rh), (lp, rp), (lp, lk), (lk, lf), (rp, rk), (rk, rf)):
        p.line([a, b], w=w)
    p.dot(head, 0.078)
    rings = (le, re, lk, rk)
    for j in rings:
        p.dot(j, 0.058)
    p.cut(lambda d: [d.ellipse([*P(j[0] - 0.027, j[1] - 0.027), *P(j[0] + 0.027, j[1] + 0.027)], fill=255) for j in rings])
    for j in (lh, rh, lf, rf):
        p.dot(j, 0.04)
    return p.img


def art_ocr() -> Image.Image:
    """A small faint skeleton hands its pose to a bold figure: a curved arrow between them."""
    p = Pen()
    a = 130
    sx = 0.24
    p.dot((sx, 0.43), 0.042, a)
    for seg in (((sx, 0.49), (sx, 0.63)), ((sx, 0.52), (sx - 0.08, 0.46)), ((sx, 0.52), (sx + 0.08, 0.46)),
                ((sx, 0.63), (sx - 0.06, 0.75)), ((sx, 0.63), (sx + 0.06, 0.75))):
        p.line(list(seg), w=0.036, alpha=a)
    # arrow: an arc over the gap, the head pointing down-right at the figure
    p.curve([(0.37, 0.47), (0.44, 0.39), (0.52, 0.40), (0.56, 0.45)], w=0.045)
    tip, back = (0.595, 0.525), (0.555, 0.445)
    dx, dy = tip[0] - back[0], tip[1] - back[1]
    n = math.hypot(dx, dy)
    ux, uy = dx / n, dy / n
    half = 0.055
    p.polygon([tip, (back[0] - uy * half, back[1] + ux * half), (back[0] + uy * half, back[1] - ux * half)])
    tx = 0.74
    p.dot((tx, 0.275), 0.072)
    for seg in (((tx, 0.37), (tx, 0.59)), ((tx, 0.41), (tx - 0.12, 0.32)), ((tx, 0.41), (tx + 0.12, 0.32)),
                ((tx, 0.59), (tx - 0.09, 0.80)), ((tx, 0.59), (tx + 0.09, 0.80))):
        p.line(list(seg), w=0.06)
    return p.img


ART = {"studio": art_studio, "vivo": art_vivo, "lissom": art_lissom, "autorig": art_autorig, "ocr": art_ocr}


def make(key: str) -> Image.Image:
    return with_artwork(tile(COLOURS[key]), ART[key]())


def preview(images: dict[str, Image.Image], path: str) -> None:
    """All five side by side at 128 px and below each at 32 and 16 px, on the window colour."""
    cell = 180
    sheet = Image.new("RGBA", (cell * len(images), 260), (21, 21, 21, 255))
    for i, (key, img) in enumerate(images.items()):
        big = img.resize((128, 128), Image.LANCZOS)
        sheet.alpha_composite(big, (i * cell + 26, 20))
        sheet.alpha_composite(img.resize((32, 32), Image.LANCZOS), (i * cell + 52, 170))
        sheet.alpha_composite(img.resize((16, 16), Image.LANCZOS), (i * cell + 100, 178))
    sheet.save(path)


def main(argv: list[str]) -> int:
    out = os.path.join(ROOT, "icons")
    os.makedirs(out, exist_ok=True)
    images = {}
    for key in ART:
        img = make(key)
        images[key] = img
        small = img.resize((256, 256), Image.LANCZOS)
        small.save(os.path.join(out, f"{key}.png"))
        small.save(os.path.join(out, f"{key}.ico"), sizes=[(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)])
        if key == "autorig":  # one strip with the logo at every size, left to right
            strip = Image.new("RGBA", (sum(LOGO_SIZES), max(LOGO_SIZES)), (0, 0, 0, 0))
            x = 0
            for size in LOGO_SIZES:
                strip.paste(img.resize((size, size), Image.LANCZOS), (x, 0))
                x += size
            strip.save(os.path.join(out, f"{key}.logo.png"))
        print(f"{NAMES[key]:<22} icons/{key}.png, icons/{key}.ico")
    preview(images, os.path.join(out, "preview.png"))
    if "--install" in argv:
        for key, targets in INSTALL.items():
            for rel, kind in targets:
                dst = os.path.join(WORKSPACE, rel)
                if not os.path.isdir(os.path.dirname(dst)):
                    print(f"  skipped {rel} (folder missing)")
                    continue
                shutil.copyfile(os.path.join(out, f"{key}.{kind}"), dst)
                print(f"  -> {rel}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
