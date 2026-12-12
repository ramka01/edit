#!/usr/bin/env python3
"""
Beat-synced 1:1 TikTok-style edit renderer (1080x1080, 60 fps).

Structure is reverse-engineered from the reference edit:
  * 0.00-2.07   dark intro + small white subtitle, exponential whip-zoom into the drop
  * 2.13-14.80  4 passes of an 8-beat loop (190 frames @60fps = 3.1667 s each):
                hero close-up (teal neon stripes) -> radial whip -> back shot -> strobe ->
                B&W face with growing magenta grunge + lyric -> radial whip -> full-body
                cut-out on magenta/grey grunge -> diagonal whip -> cut-out on a magenta
                wedge -> whip -> goggles close-up -> spin/glitch -> small framed insert ->
                strobe -> next pass
  * 14.50-20.43 accelerating zoom-out/spin with radial blur into black, audio fade.

Motion blur is produced by temporal super-sampling of the camera transform inside a
360-degree shutter, so blur length is exactly proportional to the instantaneous speed
of zoom / pan / rotation (sharp when the camera stops, streaked at whip peaks).

Usage:  python3 render_edit.py [--frames a:b] [--still f1,f2,...] [--out output.mp4]
"""
import argparse
import glob
import math
import os
import subprocess
import sys
from multiprocessing import Pool

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

cv2.setNumThreads(1)

# ----------------------------------------------------------------------------- paths
UPLOADS = os.environ.get("EDIT_UPLOADS", "/root/.claude/uploads/3e845ac2-2bef-5d83-b4de-754aa41dc5b1")
WORK = os.environ.get("EDIT_WORK", "/tmp/claude-0/s/731909425012/scratchpad")
ASSETS = os.path.join(WORK, "assets")          # BiRefNet masks + fan-art (see make_masks step)
CACHE = os.path.join(WORK, "cache")            # pre-cropped clip arrays (.npy)
IMAGES = os.environ.get("EDIT_IMAGES", os.path.join(ASSETS, "img"))  # fan-art 1.jpg 2.jpg 3.jpg
HERE = os.path.dirname(os.path.abspath(__file__))


def _one(pattern):
    m = glob.glob(os.path.join(UPLOADS, pattern))
    if not m:
        sys.exit(f"missing source {pattern} in {UPLOADS}")
    return m[0]


SRC = {
    "A": "670486f5*.mp4",      # hooded skin clip (1322x558)
    "B": "1b08779f*.mp4",      # goggles / grin / bottle clip (1916x802)
    "C": "0191043c*.mp4",      # fog / flare / angry clip (1918x800)
    "REF": "c7bc191e*ssstik*.mp4",
}

FONT_REG = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"

# ----------------------------------------------------------------------------- format
W = H = 1080
FPS = 60
DUR = 20.4333
NF = int(round(DUR * FPS))          # 1226 frames
CXY = (W / 2.0, H / 2.0)
SUBTITLE = ("Bravo,", "Bravo, sis.")
LYRIC = ("I'm gonna be your", "bubblegum bitch")
HANDLE = "arcane . edit"


def hex_bgr(h):
    h = h.lstrip("#")
    return np.array([int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16)], np.float32) / 255.0


BLACK = hex_bgr("#000000")
MAG = hex_bgr("#A80088")
MAG2 = hex_bgr("#C412A6")
TEAL = hex_bgr("#2EC4B6")
PURPLE = hex_bgr("#4C3785")
ORANGE = hex_bgr("#C76722")
GREY = hex_bgr("#4D5052")
SWATCHES = [TEAL, MAG2, PURPLE, ORANGE]

# ----------------------------------------------------------------------------- easing
C1 = 1.70158


def clamp01(u):
    return 0.0 if u < 0 else (1.0 if u > 1 else u)


def ease_in_expo(u, k=7.0):     # exit: explosive acceleration (extrapolates for u > 1)
    return 0.0 if u <= 0 else 2.0 ** (k * u - k)


def ease_out_back(u, s=1.2):    # entry: fast start, soft landing with a slight overshoot
    if u >= 1:
        return 1.0
    c3 = s + 1.0
    v = u - 1.0
    return 1.0 + c3 * v ** 3 + s * v ** 2


def ease_out_back_d0(s=1.2):    # d/du ease_out_back at u = 0
    return s + 3.0




def ease_out_cubic(u):
    u = clamp01(u)
    return 1 - (1 - u) ** 3


def ease_in_cubic(u):
    u = clamp01(u)
    return u ** 3


def ease_in_out_sine(u):
    u = clamp01(u)
    return 0.5 - 0.5 * math.cos(math.pi * u)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


# ----------------------------------------------------------------------------- timeline
PASS0 = 128          # 2.1333 s  (frame of the first stable close-up)
PERIOD = 190         # 3.1667 s per 8-beat loop
BEAT0, BEAT = 2.1454, 0.39880   # beat grid fitted to librosa beat track (150.4 bpm)


class Seg:
    def __init__(self, a, b, kind, **kw):
        self.a, self.b, self.kind = a, b, kind
        self.entry = kw.pop("entry", None)      # (type, frames, amount)
        self.exit = kw.pop("exit", None)
        self.strobe = kw.pop("strobe", "")      # codes for the last len(strobe) frames
        self.border = kw.pop("border", cv2.BORDER_REFLECT_101)
        self.kw = kw

    @property
    def t0(self):
        return self.a / FPS

    @property
    def t1(self):
        return self.b / FPS


def build_timeline():
    S = []
    # ---- intro: dark atmos shot, push-in, exponential whip-zoom, strobe into the drop
    S.append(Seg(0, 124, "intro", exit=("zoom", 14, math.log(4.2)), strobe="bf",
                 exit_end=122, anchor=(0.43 * W, 0.30 * H)))
    for k in range(4):
        B = PASS0 + PERIOD * k
        odd = k % 2 == 1
        a0 = 124 if k == 0 else B
        cl = "bottle" if odd else "grin"
        S.append(Seg(a0, B + 24, "closeup", clip=cl, k=k,
                     src0={"grin": 10.47 if k == 0 else 10.52, "bottle": 3.38 if k == 1 else 3.43}[cl],
                     entry=("zoom", 16 if k == 0 else 12, 0.85 if k == 0 else 0.6),
                     exit=("zoom", 5, math.log(2.6)), slices=8 if k == 0 else 4))
        S.append(Seg(B + 24, B + 44, "back", k=k, src0=9.80 if not odd else 9.84,
                     entry=("zoom", 10, 0.5), strobe="bppb"))
        S.append(Seg(B + 44, B + 70, "face", clip="angry" if odd else "eyes", k=k,
                     src0=26.17 if odd else 13.07,
                     entry=("pan", 12, (1.0, 0.0), 360), exit=("zoom", 5, math.log(2.4))))
        S.append(Seg(B + 70, B + 94, "full", k=k, variant="grey" if odd else "mag",
                     who="arm" if odd else "fan1", src0=2.27,
                     entry=("zoom", 10, 0.40), exit=("pan", 5, (0.62, -0.78), 900),
                     border=cv2.BORDER_CONSTANT))
        if k == 2:
            # extra beat: small framed insert lands on the 10.52 s beat (~10.5 s)
            S.append(Seg(B + 94, B + 118, "sit", k=k, who="fan2",
                         entry=("pan", 16, (0.62, -0.78), 420), exit=("pan", 4, (0.0, -1.0), 700),
                         border=cv2.BORDER_CONSTANT))
            S.append(Seg(B + 118, B + 144, "insert", k=k, clip="armp", src0=2.72,
                         entry=("pan", 10, (0.0, -1.0), 420), exit=("pan", 5, (-1.0, 0.0), 1000),
                         border=cv2.BORDER_CONSTANT))
        else:
            S.append(Seg(B + 94, B + 144, "sit", k=k, who="fan3" if odd else "fan2",
                         entry=("pan", 16, (0.62, -0.78), 420), exit=("pan", 5, (-1.0, 0.0), 1000),
                         pulse=True, border=cv2.BORDER_CONSTANT))
        S.append(Seg(B + 144, B + 166, "goggles", k=k, src0=[4.05, 4.62, 4.36, 4.08][k],
                     entry=("pan", 10, (-1.0, 0.0), 400),
                     exit=("spin", 5, 70.0) if not odd else None, vhs=(k == 1)))
        if k < 3:
            S.append(Seg(B + 166, B + 190, "insert", k=k, clip="hood",
                         src0=[6.20, 6.62, 7.05][k],
                         entry=("spin", 12, 70.0) if not odd else ("zoom", 8, 0.35),
                         strobe="bbppbb", vhs=(k == 1), glitch_in=odd,
                         border=cv2.BORDER_CONSTANT))
        else:
            S.append(Seg(B + 166, NF, "insert", k=k, clip="hood", src0=7.00,
                         entry=("zoom", 8, 0.35), exit=("outro", 18, None), exit_start=870,
                         glitch_in=True, border=cv2.BORDER_CONSTANT))
    return S


TL = build_timeline()


def seg_at(f):
    for i, s in enumerate(TL):
        if s.a <= f < s.b:
            return i, s
    return len(TL) - 1, TL[-1]


# ----------------------------------------------------------------------------- camera
def drift(t):
    """subtle handheld micro-float, never fully still"""
    tx = 6.0 * math.sin(2 * math.pi * 0.31 * t + 1.0) + 2.6 * math.sin(2 * math.pi * 0.77 * t + 2.1)
    ty = 5.0 * math.sin(2 * math.pi * 0.27 * t + 0.4) + 2.2 * math.sin(2 * math.pi * 0.63 * t + 1.3)
    rot = 0.32 * math.sin(2 * math.pi * 0.19 * t + 0.3) + 0.12 * math.sin(2 * math.pi * 0.53 * t)
    ls = 0.006 * math.sin(2 * math.pi * 0.23 * t + 1.1)
    return ls, rot, tx, ty


CUT_TIMES = sorted({s.t0 for s in TL})


def beat_pulse(t):
    """small zoom punch on beats that do not coincide with a cut"""
    v = 0.0
    n0 = int((t - BEAT0) / BEAT) - 1
    for n in (n0, n0 + 1, n0 + 2):
        tb = BEAT0 + n * BEAT
        if tb > t or tb < 2.3 or tb > 14.4:
            continue
        if min(abs(tb - c) for c in CUT_TIMES) < 0.12:
            continue
        d = t - tb
        att = 1.0 - math.exp(-d / 0.018)
        v += 0.028 * att * math.exp(-d / 0.16)
    return v


def camera(seg, t):
    """returns (log_scale, rot_deg, tx, ty) for segment seg at absolute time t (sub-frame ok)"""
    ls, rot, tx, ty = drift(t)
    ls += math.log(1.075)                       # base overscan so drift never shows edges
    # slow push-ins
    tl = t - seg.t0
    dur = seg.t1 - seg.t0
    if seg.kind == "intro":
        ls += 0.07 * ease_in_out_sine(tl / 1.8)
    elif seg.kind in ("full", "sit", "face"):
        ls += 0.045 * (tl / max(dur, 1e-3))
    elif seg.kind == "back":
        ls += 0.05 * (tl / max(dur, 1e-3))
    if seg.kw.get("pulse"):
        ls += beat_pulse(t)

    # entry: incoming shot keeps the inertia of the outgoing whip, settles with overshoot
    if seg.entry:
        typ, nfr, amt = seg.entry[0], seg.entry[1], seg.entry[2:]
        u = (t - seg.t0) / (nfr / FPS)
        e = 1.0 - ease_out_back(u, 1.25)
        if typ == "zoom":
            ls += -amt[0] * e
        elif typ == "pan":
            (dx, dy), dist = amt
            tx += dx * dist * e
            ty += dy * dist * e
            ls += 0.42 * max(e, 0.0)     # whip-zoom: overscan so the pan never exposes edges
        elif typ == "spin":
            rot += amt[0] * e
            ls += -0.55 * e
    # exit: explosive exponential acceleration
    if seg.exit:
        typ, nfr, amt = seg.exit[0], seg.exit[1], seg.exit[2:]
        end = seg.kw.get("exit_end", seg.b) / FPS
        start = seg.kw.get("exit_start", None)
        if start is not None:
            st = start / FPS
            u = (t - st) / (nfr / FPS)
        else:
            u = (t - (end - nfr / FPS)) / (nfr / FPS)
        e = ease_in_expo(u)
        if typ == "zoom":
            anchor = seg.kw.get("anchor")
            if anchor:   # zoom about a point of interest and pull it to the centre
                s_base = math.exp(ls)
                px, py = anchor[0] - CXY[0], anchor[1] - CXY[1]
                grow = s_base * (math.exp(amt[0] * e) - 1.0)
                pull = s_base * min(1.0, e * 2.5)
                tx -= (grow + pull) * px
                ty -= (grow + pull) * py
            ls += amt[0] * e
            rot += 2.5 * e
        elif typ == "pan":
            (dx, dy), dist = amt
            tx -= dx * dist * e
            ty -= dy * dist * e
            ls += 0.30 * e
        elif typ == "spin":
            rot -= amt[0] * e
            ls += 0.55 * e
        elif typ == "outro":
            e = ease_in_expo(min(u, 1.0), 6.0) if u > 0 else 0.0
            ls -= 3.2 * e
            rot -= 220.0 * e
    return ls, rot, tx, ty


def cam_matrix(c):
    ls, rot, tx, ty = c
    M = cv2.getRotationMatrix2D(CXY, rot, math.exp(ls))
    M[0, 2] += tx
    M[1, 2] += ty
    return M


_GY, _GX = np.mgrid[0:H:30, 0:W:30].astype(np.float32)


def _apply(M, x, y):
    return M[0, 0] * x + M[0, 1] * y + M[0, 2], M[1, 0] * x + M[1, 1] * y + M[1, 2]


def warp_motion_blur(img, seg, t, shutter=1.0):
    """temporal super-sampling of the camera: blur length proportional to velocity"""
    ta, tb = t - 0.5 * shutter / FPS, t + 0.5 * shutter / FPS
    Ma, Mb = cam_matrix(camera(seg, ta)), cam_matrix(camera(seg, tb))
    # displacement of every output pixel over the shutter (coarse grid)
    Mai = cv2.invertAffineTransform(Ma)
    sx, sy = _apply(Mai, _GX, _GY)
    bx, by = _apply(Mb, sx, sy)
    disp = np.hypot(bx - _GX, by - _GY)
    dmax = float(disp.max())
    K = int(np.clip(math.ceil(dmax / 2.5), 1, 72))
    if K == 1:
        M = cam_matrix(camera(seg, t))
        return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=seg.border), 0.0
    acc = np.zeros_like(img)
    for i in range(K):
        ti = ta + (tb - ta) * (i + 0.5) / K
        acc += cv2.warpAffine(img, cam_matrix(camera(seg, ti)), (W, H), flags=cv2.INTER_LINEAR,
                              borderMode=seg.border)
    acc /= K
    step = dmax / K
    if step > 1.2:   # fill the gaps between discrete samples where the trail is long
        local = cv2.resize(disp / K, (W, H), interpolation=cv2.INTER_LINEAR)
        wgt = np.clip((local - 1.0) / 2.0, 0, 1)[..., None]
        bl = cv2.GaussianBlur(acc, (0, 0), step * 0.6)
        acc = acc * (1 - wgt) + bl * wgt
    return acc, dmax


# ----------------------------------------------------------------------------- textures
def fbm(seed, octaves=(3, 6, 12, 24, 48, 96, 192, 384), pers=0.58):
    rng = np.random.default_rng(seed)
    acc = np.zeros((H, W), np.float32)
    amp, tot = 1.0, 0.0
    for o in octaves:
        n = rng.random((o + 3, o + 3)).astype(np.float32)
        big = cv2.resize(n, (int(W * (o + 3) / o), int(H * (o + 3) / o)), interpolation=cv2.INTER_CUBIC)
        acc += amp * big[:H, :W]
        tot += amp
        amp *= pers
    acc /= tot
    lo, hi = np.percentile(acc, 1), np.percentile(acc, 99)
    return np.clip((acc - lo) / (hi - lo), 0, 1)


YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)


class Tex:
    """procedural grunge fields (anti-aliased thresholds -> soft, ladder-free edges)"""

    def __init__(self):
        f1, f2, f3, f4 = fbm(11), fbm(23), fbm(37), fbm(41, octaves=(48, 96, 192, 384, 540))
        self.f3 = f3
        xn, yn = XX / W, YY / H
        edge = np.minimum(np.minimum(xn, 1 - xn), np.minimum(yn, 1 - yn))      # 0 at border
        border = np.clip(1.0 - edge / 0.30, 0, 1) ** 1.6
        g = f1 * 0.62 + border * 0.95 + (yn ** 3) * 0.25
        self.black_full = smoothstep(0.735, 0.765, g)                        # black grunge frame
        self.black_full_rim = smoothstep(0.695, 0.725, g) - self.black_full  # magenta fringe
        sp = smoothstep(0.80, 0.83, f4) * smoothstep(0.35, 0.6, border + f1 * 0.3)
        self.black_full = np.clip(self.black_full + sp, 0, 1)
        self.paint = (f2 - 0.5) * 0.10 + (f4 - 0.5) * 0.06                  # painterly texture
        # face slot: magenta grows from the right edge
        self.grow = f2 * 0.55 + xn * 0.95 + (f3 - 0.5) * 0.2
        # wedge for the sitting slot
        x0t, x1b = 0.40 * W, 1.03 * W
        right = ((XX - x0t) * (0.93 * H) - (x1b - x0t) * YY) / math.hypot(0.93 * H, x1b - x0t)
        lx0, lx1 = 0.08 * W, 0.50 * W
        left = ((XX - lx0) * H - (lx1 - lx0) * YY) / math.hypot(H, lx1 - lx0)
        left = left + (f1 - 0.5) * 230 + (f4 - 0.5) * 60
        self.wedge = smoothstep(-1.5, 1.5, -right) * smoothstep(-2.0, 2.0, left)
        self.wedge *= 1.0 - smoothstep(0.70, 0.73, f3 * 0.5 + yn * 0.62)    # grunge at the bottom
        sp2 = smoothstep(0.83, 0.86, f4) * smoothstep(0, 80, left) * 0.9
        self.wedge = np.clip(self.wedge - sp2, 0, 1)
        r2 = ((xn - 0.5) ** 2 + (yn - 0.5) ** 2) * 2.0
        self.vig = (1.0 - 0.32 * r2 ** 1.3)[..., None].astype(np.float32)
        self.vig_strong = np.clip(1.0 - 0.9 * r2 ** 1.1, 0.05, 1)[..., None].astype(np.float32)
        rng = np.random.default_rng(5)
        self.grain = [rng.normal(0, 1, (H, W)).astype(np.float32) for _ in range(6)]


# ----------------------------------------------------------------------------- text
def text_rgba(lines, font_path, size, color=(255, 255, 255), gap=1.18, align="left", drop=None, seed=0):
    font = ImageFont.truetype(font_path, size)
    rng = np.random.default_rng(seed)
    if drop:
        lines = ["".join(" " if (c != " " and rng.random() < drop) else c for c in ln) for ln in lines]
    asc, desc = font.getmetrics()
    lh = int(size * gap)
    wmax = max(int(font.getlength(ln)) for ln in lines) + 8
    img = Image.new("RGBA", (wmax, lh * len(lines) + desc + 6), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, ln in enumerate(lines):
        lw = font.getlength(ln)
        x = 4 if align == "left" else (wmax - lw) / 2
        d.text((x, 2 + i * lh), ln, font=font, fill=tuple(color) + (255,))
    a = np.asarray(img).astype(np.float32) / 255.0
    return a[..., [2, 1, 0]], a[..., 3:4]


def paste(dst, rgb, a, x, y, opacity=1.0):
    h, w = a.shape[:2]
    x, y = int(round(x)), int(round(y))
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, W), min(y + h, H)
    if x1 <= x0 or y1 <= y0:
        return dst
    sa = a[y0 - y:y1 - y, x0 - x:x1 - x] * opacity
    dst[y0:y1, x0:x1] = dst[y0:y1, x0:x1] * (1 - sa) + rgb[y0 - y:y1 - y, x0 - x:x1 - x] * sa
    return dst


# ----------------------------------------------------------------------------- clips
CLIP_SPECS = {
    # name: source, first/last source frame (30 fps), crop centre x (or callable), mask dir
    "intro": ("C", 612, 676, 820, None, None),
    "grin": ("B", 313, 330, 800, "grin", None),
    "bottle": ("B", 101, 117, 960, "bottle", None),
    "back": ("B", 293, 306, 880, None, None),
    "eyes": ("B", 391, 406, 760, "eyes", None),
    "angry": ("C", 784, 799, 740, "angry", None),
    "arm": ("C", 67, 83, 1050, "arm", None),
    "gog": ("B", 120, 152, lambda t: 1250 + (t - 4.0) * 220, None, None),
    "hood": ("A", 185, 231, 640, None, 0.52),
    "armp": ("C", 81, 98, 1060, None, 0.52),
}
INSERT_W, INSERT_H = 276, 530
INSERT_X, INSERT_Y = (W - INSERT_W) // 2, 268


def unsharp(img, amt=0.35, sigma=1.2):
    bl = cv2.GaussianBlur(img, (0, 0), sigma)
    return np.clip(img * (1 + amt) - bl * amt, 0, 255)


def prep_clip(name):
    os.makedirs(CACHE, exist_ok=True)
    fpath = os.path.join(CACHE, f"{name}_f.npy")
    mpath = os.path.join(CACHE, f"{name}_m.npy")
    if os.path.exists(fpath):
        return
    src, f0, f1, cx, mdir, portrait = CLIP_SPECS[name]
    cap = cv2.VideoCapture(_one(SRC[src]))
    cap.set(cv2.CAP_PROP_POS_FRAMES, f0)
    frames, masks = [], []
    for fi in range(f0, f1 + 1):
        ok, fr = cap.read()
        if not ok:
            break
        h, w = fr.shape[:2]
        c = cx(fi / 30.0) if callable(cx) else cx
        sw = int(round(h * portrait)) if portrait else h
        x0 = int(np.clip(round(c - sw / 2), 0, w - sw))
        crop = fr[:, x0:x0 + sw].astype(np.float32)
        size = (INSERT_W, INSERT_H) if portrait else (W, H)
        out = cv2.resize(crop, size, interpolation=cv2.INTER_LANCZOS4)
        out = unsharp(out, 0.25 if portrait else 0.4)
        frames.append(out.astype(np.uint8))
        if mdir:
            m = cv2.imread(os.path.join(ASSETS, mdir, f"m_{fi:04d}.png"), 0)
            m = cv2.resize(m[:, x0:x0 + sw], size, interpolation=cv2.INTER_LINEAR)
            masks.append(m)
    np.save(fpath, np.stack(frames))
    if masks:
        np.save(mpath, np.stack(masks))


class Clip:
    def __init__(self, name):
        self.f0 = CLIP_SPECS[name][1]
        self.fr = np.load(os.path.join(CACHE, f"{name}_f.npy"), mmap_mode="r")
        mp = os.path.join(CACHE, f"{name}_m.npy")
        self.mk = np.load(mp, mmap_mode="r") if os.path.exists(mp) else None

    def get(self, ts):
        """frame-blended fetch (30 fps source -> 60 fps output) at source time ts"""
        f = ts * 30.0 - self.f0
        n = len(self.fr)
        f = min(max(f, 0.0), n - 1.0)
        i = int(math.floor(f))
        w = f - i
        j = min(i + 1, n - 1)
        img = self.fr[i].astype(np.float32) * (1 - w) + self.fr[j].astype(np.float32) * w
        img /= 255.0
        a = None
        if self.mk is not None:
            m = self.mk[i].astype(np.float32) * (1 - w) + self.mk[j].astype(np.float32) * w
            a = refine_alpha(m / 255.0)
        return img, a


def refine_alpha(a, erode=0, blur=1.1):
    a = np.clip((a - 0.06) / 0.88, 0, 1).astype(np.float32)
    if erode:
        a = cv2.erode(a, np.ones((2 * erode + 1, 2 * erode + 1), np.uint8))
    if blur:
        a = cv2.GaussianBlur(a, (0, 0), blur)
    return a


MASK_JOBS = [("grin", "B", 313, 330), ("bottle", "B", 101, 117), ("eyes", "B", 391, 406),
             ("angry", "C", 784, 799), ("arm", "C", 67, 83)]


def make_masks():
    """BiRefNet (rembg birefnet-general-lite) mattes for every cut-out shot (cached)"""
    todo = [j for j in MASK_JOBS if not os.path.exists(os.path.join(ASSETS, j[0], f"m_{j[3]:04d}.png"))]
    fans = [i for i in (1, 2, 3) if not os.path.exists(os.path.join(ASSETS, f"fan{i}", "mask.png"))]
    if not todo and not fans:
        return
    from rembg import new_session, remove
    sess = new_session("birefnet-general-lite")
    for i in fans:
        out = os.path.join(ASSETS, f"fan{i}")
        os.makedirs(out, exist_ok=True)
        im = Image.open(os.path.join(IMAGES, f"{i}.jpg")).convert("RGB")
        im.save(os.path.join(out, "frame.png"))
        remove(im, session=sess, only_mask=True, post_process_mask=False).save(os.path.join(out, "mask.png"))
    for name, src, f0, f1 in todo:
        out = os.path.join(ASSETS, name)
        os.makedirs(out, exist_ok=True)
        cap = cv2.VideoCapture(_one(SRC[src]))
        cap.set(cv2.CAP_PROP_POS_FRAMES, f0)
        for fi in range(f0, f1 + 1):
            ok, fr = cap.read()
            if not ok:
                break
            mp = os.path.join(out, f"m_{fi:04d}.png")
            if not os.path.exists(mp):
                rgb = Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
                remove(rgb, session=sess, only_mask=True, post_process_mask=False).save(mp)
            print("mask", name, fi, flush=True)


def prep_fan(i, height_frac, cx_frac, bottom_frac, name):
    """fan-art cut-out from a white background: erode, de-fringe (un-premultiply white)"""
    path = os.path.join(CACHE, f"{name}.npz")
    if os.path.exists(path):
        return
    im = cv2.imread(os.path.join(ASSETS, f"fan{i}", "frame.png")).astype(np.float32) / 255.0
    m = cv2.imread(os.path.join(ASSETS, f"fan{i}", "mask.png"), 0).astype(np.float32) / 255.0
    ys, xs = np.where(m > 0.5)
    by0, by1, bx0, bx1 = ys.min(), ys.max(), xs.min(), xs.max()
    s = height_frac * H / (by1 - by0)
    sw, sh = int(im.shape[1] * s), int(im.shape[0] * s)
    im = cv2.resize(im, (sw, sh), interpolation=cv2.INTER_LANCZOS4)
    m = cv2.resize(m, (sw, sh), interpolation=cv2.INTER_LINEAR)
    a = np.clip((m - 0.08) / 0.84, 0, 1)
    a = cv2.erode(a, np.ones((3, 3), np.uint8))
    a = cv2.GaussianBlur(a, (0, 0), 0.9)
    aa = np.maximum(a, 0.08)[..., None]
    col = np.clip((im - (1 - aa)) / aa, 0, 1)            # remove white contamination
    col = np.clip((col - 0.03) * 1.08, 0, 1)             # a bit more punch
    rgb = np.zeros((H, W, 3), np.float32)
    al = np.zeros((H, W), np.float32)
    ox = int(cx_frac * W - (bx0 + bx1) / 2 * s)
    oy = int(bottom_frac * H - by1 * s)
    x0, y0 = max(ox, 0), max(oy, 0)
    x1, y1 = min(ox + sw, W), min(oy + sh, H)
    rgb[y0:y1, x0:x1] = col[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
    al[y0:y1, x0:x1] = a[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
    np.savez(path, rgb=rgb.astype(np.float16), a=al.astype(np.float16))


# ----------------------------------------------------------------------------- looks
def luma(img):
    return img[..., 0] * 0.114 + img[..., 1] * 0.587 + img[..., 2] * 0.299


def saturate(img, k):
    l = luma(img)[..., None]
    return np.clip(l + (img - l) * k, 0, None)


def grade_teal(img, shadow=0.07, contrast=1.15, sat=0.95):
    l = luma(img)[..., None]
    out = (img - 0.5) * contrast + 0.5
    out = saturate(out, sat)
    out = out + TEAL * shadow * (1 - l) ** 2 - np.array([0.0, 0.0, 0.015], np.float32) * (1 - l)
    return np.clip(out, 0, 1)


def grade_bw_keep_blue(img):
    l = luma(img)
    g = np.clip((l - 0.07) / 0.72, 0, 1)
    g = g * g * (3 - 2 * g)
    g = g ** 0.92
    hsv = cv2.cvtColor((np.clip(img, 0, 1) * 255).astype(np.uint8), cv2.COLOR_BGR2HSV)
    hue, sat = hsv[..., 0].astype(np.float32), hsv[..., 1].astype(np.float32) / 255
    keep = smoothstep(80, 92, hue) * (1 - smoothstep(118, 128, hue)) * smoothstep(0.18, 0.35, sat)
    keep = cv2.GaussianBlur(keep, (0, 0), 1.5)[..., None]
    gray = np.repeat(g[..., None], 3, axis=2) * np.array([1.0, 0.985, 0.96], np.float32)
    col = np.clip(saturate(img * 1.25, 1.6), 0, 1)
    return gray * (1 - keep) + col * keep


def stripes(t, phase0=0.0):
    """moving neon teal diagonal light bars (background of the hero close-ups)"""
    ang = math.radians(22)
    nx, ny = -math.sin(ang), math.cos(ang)
    p = (XX * nx + YY * ny) / 150.0 - t * 1.35 + phase0
    fr = p - np.floor(p)
    core = np.exp(-((fr - 0.5) / 0.05) ** 2)
    glow = np.exp(-((fr - 0.5) / 0.17) ** 2) * 0.28
    q = (XX * math.cos(ang) + YY * math.sin(ang)) / 260.0 + np.floor(p) * 0.37 + t * 0.4
    dash = smoothstep(0.15, 0.25, q - np.floor(q)) * (1 - smoothstep(0.80, 0.90, q - np.floor(q)))
    fall = np.clip(0.35 + YY / H, 0, 1.2)
    inten = (core + glow) * (0.35 + 0.65 * dash) * fall
    return inten[..., None] * TEAL[None, None, :] * 1.15


# ----------------------------------------------------------------------------- renderer
class LazyClips(dict):
    def __missing__(self, name):
        self[name] = Clip(name)
        return self[name]


class Ctx:
    def __init__(self):
        self.tex = Tex()
        self.clips = LazyClips()
        self.fan = {}
        for n in ("fan1_full", "fan2_sit", "fan3_sit"):
            d = np.load(os.path.join(CACHE, f"{n}.npz"))
            self.fan[n] = (d["rgb"].astype(np.float32), d["a"].astype(np.float32))
        self.sub = [text_rgba([s], FONT_REG, 25) for s in SUBTITLE]
        self.lyric_dark = [text_rgba(list(LYRIC), FONT_BOLD, 23, (20, 0, 18), drop=d, seed=i)
                           for i, d in enumerate((0.45, 0.25, 0.12, 0.0))]
        self.lyric_mag = [text_rgba(list(LYRIC), FONT_BOLD, 23, (168, 0, 136), drop=d, seed=i)
                          for i, d in enumerate((0.45, 0.25, 0.12, 0.0))]
        self.handle_dark = text_rgba([HANDLE], FONT_REG, 13, (20, 0, 18))
        self.handle_mag = text_rgba([HANDLE], FONT_REG, 13, (168, 0, 136))
        self.tiny = text_rgba(["// 0" + str(i) for i in range(1, 4)], FONT_REG, 12, (235, 235, 235), gap=1.5)
        self.tiny2 = text_rgba(["J1NX", "---- --"], FONT_REG, 12, (235, 235, 235), gap=1.5)


def lyric_variant(ctx, tl, t_on, mag=False):
    if tl < t_on:
        return None
    idx = min(int((tl - t_on) / 0.045), 3)
    return (ctx.lyric_mag if mag else ctx.lyric_dark)[idx]


def content(ctx, seg, t):
    """the un-transformed layer of a segment at absolute time t (float32 BGR)"""
    tl = t - seg.t0
    kw = seg.kw
    tex = ctx.tex
    if seg.kind == "intro":
        img, _ = ctx.clips["intro"].get(20.40 + t)
        img = np.clip((img - 0.07) / 0.80, 0, 1) ** 1.22 * 1.0
        img = grade_teal(img, 0.05, 1.12, 0.8) * tex.vig_strong
        return img

    if seg.kind == "closeup":
        img, a = ctx.clips[kw["clip"]].get(kw["src0"] + tl)
        char = grade_teal(img * 1.06, 0.05, 1.12, 1.05)
        a3 = a[..., None]
        bg = img * 0.20 * np.array([1.0, 0.85, 0.8], np.float32)
        bg = bg + stripes(t, phase0=kw["k"] * 0.31)
        out = char * a3 + bg * (1 - a3)
        rim = a * (1.0 - cv2.GaussianBlur(a, (0, 0), 9.0))
        out = out + TEAL[None, None, :] * np.clip(rim * 1.6, 0, 1)[..., None] * 0.55
        return out * tex.vig

    if seg.kind == "back":
        img, _ = ctx.clips["back"].get(kw["src0"] + tl)
        u = tl / (seg.t1 - seg.t0)
        dark = 1.0 - 0.55 * ease_in_cubic(u)
        img = grade_teal(saturate(img, 0.75), 0.06, 1.18, 1.0) * dark
        return img * tex.vig

    if seg.kind == "face":
        img, a = ctx.clips[kw["clip"]].get(kw["src0"] + tl)
        bw = grade_bw_keep_blue(img)
        grow_u = ease_out_cubic((tl - 0.07) / 0.30)
        th = 1.75 - 1.05 * grow_u
        g = smoothstep(th - 0.012, th + 0.012, tex.grow)
        person = np.clip(a * 1.15, 0, 1)
        deep = smoothstep(th + 0.22, th + 0.42, tex.grow)   # far edge may paint over the body
        g = g * (1 - person * 0.94 * (1 - deep))
        k = kw["k"]
        if k % 2 == 0:
            fill = MAG[None, None, :] * (1 + tex.paint[..., None])
        else:
            rim = np.clip(g * (1 - g) * 4.5, 0, 1)[..., None]
            fill = GREY[None, None, :] * (1 + tex.paint[..., None]) * (1 - rim) + MAG[None, None, :] * rim
        spots = smoothstep(0.62, 0.66, tex.f3) * smoothstep(th - 0.06, th, tex.grow) * \
            (1 - smoothstep(th + 0.05, th + 0.14, tex.grow)) * (1 - person) * (grow_u > 0.05)
        out = bw * (1 - g[..., None]) + fill * g[..., None]
        out = out * (1 - spots[..., None] * 0.9)
        lv = lyric_variant(ctx, tl, 0.20, mag=False)
        if lv is not None:
            paste(out, lv[0], lv[1], 0.715 * W, 0.40 * H)
            paste(out, *ctx.handle_dark, 0.715 * W + 4, 0.40 * H + 58)
        return out

    if seg.kind == "full":
        if kw["variant"] == "mag":
            bg = MAG[None, None, :] * (1 + tex.paint[..., None])
            bg = bg * (1 - tex.black_full[..., None])
            txt, hnd = ctx.lyric_dark, ctx.handle_dark
        else:
            bg = GREY[None, None, :] * (1 + tex.paint[..., None])
            bg = bg * (1 - (tex.black_full + tex.black_full_rim)[..., None]) + \
                MAG[None, None, :] * tex.black_full_rim[..., None]
            txt, hnd = ctx.lyric_mag, ctx.handle_mag
        bg = np.ascontiguousarray(bg, dtype=np.float32)
        lv = txt[min(int(max(tl - 0.02, 0) / 0.045), 3)]
        paste(bg, lv[0], lv[1], 0.125 * W, 0.47 * H)
        paste(bg, *hnd, 0.125 * W + 4, 0.47 * H + 58)
        if kw["who"] == "fan1":
            rgb, a = ctx.fan["fan1_full"]
        else:
            rgb, a = ctx.clips["arm"].get(kw["src0"] + tl)
            rgb = grade_teal(rgb * 1.35, 0.04, 1.2, 1.1)
        a3 = a[..., None]
        return bg * (1 - a3) + rgb * a3

    if seg.kind == "sit":
        wedge = tex.wedge
        drift_px = 30.0 * ease_out_cubic(tl / 0.8)
        Mw = np.float32([[1, 0, -drift_px], [0, 1, drift_px * 0.6]])
        wedge = cv2.warpAffine(wedge, Mw, (W, H), borderMode=cv2.BORDER_REFLECT_101)
        out = (MAG[None, None, :] * (1 + tex.paint[..., None])) * wedge[..., None]
        out = np.ascontiguousarray(out, dtype=np.float32)
        # ghost (double exposure) of the previous full-body cut-out drifting out on the left
        prev = ctx.fan["fan1_full"] if kw["k"] % 2 == 0 else None
        if prev is not None:
            ga = 0.30 * (1 - ease_out_cubic(tl / 0.55))
            if ga > 0.005:
                Mg = np.float32([[0.92, 0, -300 - 80 * tl], [0, 0.92, 40]])
                gr = cv2.warpAffine(prev[0], Mg, (W, H))
                gaa = cv2.warpAffine(prev[1], Mg, (W, H))[..., None] * ga
                out = out * (1 - gaa) + gr * gaa
        rgb, a = ctx.fan[kw["who"] + "_sit"]
        a3 = a[..., None]
        out = out * (1 - a3) + rgb * a3
        lv = ctx.lyric_dark[min(int(max(tl - 0.1, 0) / 0.05), 3)]
        paste(out, lv[0], lv[1], 0.58 * W, 0.045 * H, opacity=0.8)
        return out

    if seg.kind == "goggles":
        ts = kw["src0"] + tl
        img, _ = ctx.clips["gog"].get(ts)
        img = grade_teal(img * 1.05, 0.10, 1.16, 0.95)
        return img * tex.vig

    if seg.kind == "insert":
        img, _ = ctx.clips[kw["clip"]].get(kw["src0"] + tl)
        if kw["clip"] == "armp":      # night shot: lift it so it reads inside the small frame
            img = np.clip(img * 1.9, 0, 1) ** 0.85
        img = grade_teal(img, 0.03, 1.1, 0.92)
        out = np.zeros((H, W, 3), np.float32)
        out[INSERT_Y:INSERT_Y + INSERT_H, INSERT_X:INSERT_X + INSERT_W] = img
        paste(out, *ctx.tiny, INSERT_X + INSERT_W + 10, INSERT_Y + 140, opacity=0.75)
        paste(out, *ctx.tiny2, INSERT_X - 58, INSERT_Y + 330, opacity=0.75)
        return out
    raise ValueError(seg.kind)


# ----------------------------------------------------------------------------- glitch fx
def rgb_split(img, dx):
    dx = int(round(dx))
    if dx == 0:
        return img
    out = img.copy()
    out[..., 0] = np.roll(img[..., 0], dx, axis=1)
    out[..., 2] = np.roll(img[..., 2], -dx, axis=1)
    return out


def slices(img, rng, n, amp):
    out = img.copy()
    for _ in range(n):
        y = int(rng.integers(0, H - 10))
        h = min(int(rng.integers(6, 70)), H - y)
        out[y:y + h] = np.roll(img[y:y + h], int(rng.normal(0, amp)), axis=1)
    return out


def blocks(img, rng, n, amp):
    out = img.copy()
    for _ in range(n):
        bw, bh = int(rng.integers(60, 360)), int(rng.integers(20, 120))
        x, y = int(rng.integers(0, W - bw)), int(rng.integers(0, H - bh))
        sx = int(np.clip(x + rng.normal(0, amp), 0, W - bw))
        sy = int(np.clip(y + rng.normal(0, amp * 0.3), 0, H - bh))
        out[y:y + bh, x:x + bw] = img[sy:sy + bh, sx:sx + bw]
    return out


def vhs(img, rng, strength):
    """teal VHS tracking tears: partial-width shifted bands, tint, noise, scanlines"""
    out = rgb_split(img, 3 + 7 * strength)
    for _ in range(int(2 + 4 * strength)):
        y = int(rng.integers(0, H - 20))
        h = min(int(rng.integers(4, int(16 + 50 * strength))), H - y)
        sh = int(rng.normal(0, 70 * strength + 12))
        band = np.roll(out[y:y + h], sh, axis=1)
        tint = 0.22 + 0.33 * rng.random()
        rown = rng.random((h, 1, 1)).astype(np.float32) * 0.30 * strength
        nz = rng.random((h, W, 1)).astype(np.float32) * 0.16 * strength
        band = band * (1 - tint) + TEAL * (tint + rown) + nz
        x0 = int(rng.integers(-W // 3, W // 2))
        x1 = x0 + int(rng.integers(W // 3, W + W // 3))
        xs = np.arange(W, dtype=np.float32)
        m = (smoothstep(x0, x0 + 60, xs) * (1 - smoothstep(x1 - 60, x1, xs)))[None, :, None]
        out[y:y + h] = np.clip(out[y:y + h] * (1 - m) + band * m, 0, 1.2)
    for _ in range(int(1 + 2 * strength)):
        y = int(rng.integers(0, H - 3))
        out[y:y + 2] = out[y:y + 2] * 0.35 + np.array([0.95, 1.0, 0.9], np.float32) * 0.65
    scan = (1.0 - 0.08 * ((np.arange(H) % 3) == 0)).astype(np.float32)[:, None, None]
    return out * scan


def glitch_flash(img, rng):
    sm = cv2.blur(img, (151, 1))
    out = np.clip(sm * 1.9 + 0.05, 0, 1.4)
    for _ in range(7):
        y = int(rng.integers(0, H - 40))
        h = min(int(rng.integers(10, 80)), H - y)
        x0 = int(rng.integers(0, W // 2))
        out[y:y + h, x0:x0 + int(rng.integers(150, 700))] = np.array([1.0, 0.97, 0.9]) * (0.8 + 0.2 * rng.random())
    return rgb_split(out, 10)


# ----------------------------------------------------------------------------- frame
def render_core(ctx, si, f):
    seg = TL[si]
    t = f / FPS
    img = content(ctx, seg, t)
    out, dmax = warp_motion_blur(img, seg, t)
    if seg.kind == "intro":           # exposure ramps up with the whip-zoom
        u = (f - (122 - 14)) / 14.0
        if u > 0:
            out = out * (1.0 + 2.2 * ease_in_expo(u, 6.0))
    if seg.kind == "insert" and seg.exit and seg.exit[0] == "outro":
        u = (f - seg.kw["exit_start"]) / seg.exit[1]
        if u > 0:
            out = out * (1.0 - ease_in_cubic(u) ** 0.7)
    # exposure bloom at whip peaks (speed-driven)
    sp = float(np.clip((dmax - 30.0) / 420.0, 0, 1))
    if sp > 0:
        out = out * (1 + 0.45 * sp) + 0.05 * sp
    return out


def render_frame(ctx, f):
    t = f / FPS
    if f >= 888:                                  # outro finished -> pure black
        return np.zeros((H, W, 3), np.uint8)
    si, seg = seg_at(f)
    rng = np.random.default_rng(1000 + f)
    # strobe codes: b = black, p = dim preview of next shot, f = flash preview
    code = ""
    if seg.strobe and f >= seg.b - len(seg.strobe):
        code = seg.strobe[f - (seg.b - len(seg.strobe))]
    if code == "b":
        return np.zeros((H, W, 3), np.uint8)
    if code in ("p", "f"):
        nxt = TL[si + 1]
        out = render_core(ctx, si + 1, nxt.a)
        out = out * 0.55 if code == "p" else np.clip(out * 1.5 + 0.12, 0, 1.3)
    else:
        out = render_core(ctx, si, f)

    tl = t - seg.t0
    # --- screen-space overlays / fx
    if seg.kind == "intro":
        if 0.80 <= t < 1.93:
            s = ctx.sub[0] if t < 1.13 else ctx.sub[1]
            sx = (W - s[1].shape[1]) / 2
            paste(out, s[0] * 0 , cv2.GaussianBlur(s[1], (0, 0), 1.5)[..., None] * 0.8, sx + 1, 1014 + 2)
            paste(out, s[0], s[1], sx, 1014)
        fade = ease_out_cubic((t - 0.10) / 0.30)
        out = out * fade
        if 116 <= f < 122:
            out = blocks(out, rng, 9, 90)
            out = rgb_split(out, 6)
    if seg.kind == "closeup" and code == "":
        n = seg.kw["slices"]
        fr_in = f - seg.a
        if fr_in < n:
            amp = 120 * (1 - fr_in / n) ** 2
            out = slices(out, rng, 6, amp)
            out = rgb_split(out, 8 * (1 - fr_in / n))
            if seg.kw["k"] == 0 and fr_in < 3:
                out = np.clip(out + stripes(t)[..., :] * 0.6, 0, 1.3)
    if seg.kind in ("full", "sit") or (seg.kind == "face" and tl > 0.08):
        for i, c in enumerate(SWATCHES):
            x0, y0 = 24 + 30 * i, 23
            out[y0:y0 + 21, x0:x0 + 21] = c
    if seg.kw.get("vhs") and code == "":
        fr_in = f - seg.a
        on = (fr_in % 7) in (0, 1, 4) or seg.kind == "insert"
        if on:
            out = vhs(out, rng, 0.9 if seg.kind == "insert" else 0.55)
    if seg.kind == "insert" and seg.kw.get("glitch_in") and code == "":
        fr_in = f - seg.a
        if fr_in < 2:
            out = glitch_flash(out, rng)
        elif fr_in < 5:
            out = slices(rgb_split(out, 6), rng, 5, 50)
    if seg.kind == "goggles" and seg.exit is None and f >= seg.b - 2:
        out = glitch_flash(out, rng)            # odd passes: white glitch hit into the insert

    out = np.clip(out, 0, 1)
    # film grain (luminance), stronger in shadows
    g = ctx.tex.grain[f % 6]
    gs = np.roll(g, (f * 37) % H, axis=0)[..., None]
    out = out + gs * 0.011 * (1.15 - out)
    return (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)


# ----------------------------------------------------------------------------- driver
_CTX = None


def _init():
    global _CTX
    _CTX = Ctx()


def _work(f):
    return f, render_frame(_CTX, f).tobytes()


def prepare():
    make_masks()
    for n in CLIP_SPECS:
        prep_clip(n)
    prep_fan(1, 0.93, 0.56, 0.975, "fan1_full")
    prep_fan(2, 1.02, 0.36, 1.06, "fan2_sit")
    prep_fan(3, 1.0, 0.36, 1.05, "fan3_sit")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "output.mp4"))
    ap.add_argument("--frames", default=None, help="a:b subrange (preview)")
    ap.add_argument("--still", default=None, help="comma list of frames -> PNGs")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    prepare()
    if args.still:
        _init()
        od = os.path.join(WORK, "stills")
        os.makedirs(od, exist_ok=True)
        for f in [int(x) for x in args.still.split(",")]:
            cv2.imwrite(os.path.join(od, f"s_{f:04d}.png"), render_frame(_CTX, f))
        return
    a, b = (0, NF) if not args.frames else map(int, args.frames.split(":"))
    ref = _one(SRC["REF"])
    t0, dur = a / FPS, (b - a) / FPS
    cmd = ["ffmpeg", "-v", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-ss", f"{t0:.4f}", "-i", ref,
           "-filter_complex",
           f"[1:a]atrim=0:{dur:.4f},asetpts=PTS-STARTPTS,"
           f"afade=t=out:st={max(15.0 - t0, 0):.4f}:d=5.4333:curve=qsin,"
           f"apad=whole_dur={dur:.4f}[a]",
           "-map", "0:v", "-map", "[a]",
           "-c:v", "libx264", "-preset", "slow", "-crf", "19", "-pix_fmt", "yuv420p",
           "-profile:v", "high", "-tune", "film", "-g", "60",
           "-c:a", "aac", "-b:a", "256k", "-ar", "44100",
           "-t", f"{dur:.4f}", "-movflags", "+faststart", args.out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    frames = list(range(a, b))
    with Pool(args.workers, initializer=_init) as pool:
        for i, (f, buf) in enumerate(pool.imap(_work, frames, chunksize=2)):
            proc.stdin.write(buf)
            if i % 60 == 0:
                print(f"frame {f}/{b}", flush=True)
    proc.stdin.close()
    proc.wait()
    print("wrote", args.out)


if __name__ == "__main__":
    main()
