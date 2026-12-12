#!/usr/bin/env python3
"""
Asset preparation for the Remotion edit (no animation happens here).

  * reference audio  -> public/audio/ref.wav           (the whole timeline is bound to it)
  * live clips       -> public/clips/<name>.mp4         (30 -> 60 fps motion-compensated, reframed)
  * cut-out clips    -> public/clips/<name>_a.webm      (VP9 + alpha from BiRefNet masks)
                        public/clips/<name>.mp4         (same frames, no alpha, 30 fps)
  * fan art          -> public/img/fan{1,2,3}.png       (clean RGBA cut-outs)
  * grunge textures  -> public/tex/*.png
  * scene palettes   -> src/palettes.json               (4 swatches per scene)

Sources are looked up in $EDIT_UPLOADS (the uploaded "Запись ...mp4" recordings, the
reference "ssstik...mp4" and the fan-art images in $EDIT_IMAGES). Masks are taken from
$EDIT_MASKS/<clip>/m_XXXX.png when present, otherwise generated with rembg
(birefnet-general-lite, ~8 s / frame on CPU).

Usage: python3 tools/prepare_assets.py [--force]
"""
import argparse
import glob
import json
import math
import os
import subprocess
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PUB = os.path.join(ROOT, "public")
UPLOADS = os.environ.get("EDIT_UPLOADS", "/root/.claude/uploads/3e845ac2-2bef-5d83-b4de-754aa41dc5b1")
SCRATCH = os.environ.get("EDIT_WORK", "/tmp/claude-0/s/731909425012/scratchpad")
MASKS = os.environ.get("EDIT_MASKS", os.path.join(SCRATCH, "assets"))
IMAGES = os.environ.get("EDIT_IMAGES", os.path.join(SCRATCH, "assets", "img"))

SRC = {"A": "*185705.mp4", "B": "*185819.mp4", "C": "*190006.mp4", "REF": "*ssstik*.mp4"}
S = 1296                      # square clip size: 1080 x 1.2 (camera overscan headroom)


def src(tag):
    m = sorted(glob.glob(os.path.join(UPLOADS, SRC[tag])))
    if not m:
        sys.exit(f"missing source {SRC[tag]} in {UPLOADS}")
    return m[0]


def run(cmd):
    subprocess.run(cmd, check=True)


def need(path, force):
    if os.path.exists(path) and not force:
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return True


# ----------------------------------------------------------------------------- audio
def audio(force):
    out = os.path.join(PUB, "audio", "ref.wav")
    if need(out, force):
        run(["ffmpeg", "-v", "error", "-y", "-i", src("REF"), "-vn", "-ac", "2", "-ar", "44100",
             "-c:a", "pcm_s16le", out])


# ----------------------------------------------------------------------------- live clips
# name: (source, first frame, last frame (30 fps, inclusive), crop centre x, crop aspect w/h, out w, out h)
LIVE = {
    "intro": ("C", 600, 700, 820, 1.0, S, S),             # dark silhouette with the glowing device
    "gog": ("B", 118, 181, 1383, 1.33, 1722, S),          # goggles close-up, sparks (wide: CSS pans it)
    "back": ("B", 294, 312, 880, 1.0, S, S),              # back / braids, turning
    "hood": ("A", 186, 231, 640, 0.52, 552, 1060),        # hooded portrait for the small window
    "armp": ("C", 64, 112, 1060, 0.52, 552, 1060),        # arm raised, portrait window (~10.5 s)
}


def probe_size(path):
    cap = cv2.VideoCapture(path)
    return int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))


def live_clips(force):
    for name, (tag, f0, f1, cx, asp, ow, oh) in LIVE.items():
        out = os.path.join(PUB, "clips", f"{name}.mp4")
        if not need(out, force):
            continue
        n = f1 - f0 + 1
        sw, sh = probe_size(src(tag))
        cw = int(round(sh * asp / 2)) * 2
        x0 = int(np.clip(cx - cw // 2, 0, sw - cw))
        vf = (f"crop={cw}:{sh}:{x0}:0,"
              "minterpolate=fps=60:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1,"
              f"scale={ow}:{oh}:flags=lanczos,unsharp=5:5:0.45")
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{f0 / 30.0:.5f}", "-i", src(tag),
             "-frames:v", str(n * 2), "-vf", vf, "-an", "-c:v", "libx264", "-preset", "slow",
             "-crf", "15", "-g", "12", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out])
        print("clip", name, n, "src frames")


# ----------------------------------------------------------------------------- cut-out clips
# name: (source, first, last, crop centre x)
CUT = {
    "grin": ("B", 313, 330, 800),
    "bottle": ("B", 104, 117, 960),
    "eyes": ("B", 391, 406, 760),
    "angry": ("C", 784, 799, 740),
    "arm": ("C", 67, 83, 1050),
}


def refine_alpha(a):
    a = np.clip((a - 0.06) / 0.88, 0, 1).astype(np.float32)
    return cv2.GaussianBlur(a, (0, 0), 1.1)


def bleed(rgb, a):
    """extend edge colours under transparent pixels (no dark fringe after alpha filtering)"""
    w = (a > 0.5).astype(np.float32)
    out = rgb.copy()
    filled = w > 0.5
    for s in (2, 4, 8, 16, 32, 64):
        c = cv2.GaussianBlur(rgb * w[..., None], (0, 0), s)
        n = cv2.GaussianBlur(w, (0, 0), s)
        est = c / np.maximum(n, 1e-6)[..., None]
        take = (~filled) & (n > 1e-3)
        out[take] = est[take]
        filled |= take
    return np.clip(out, 0, 255)


def rembg_mask(frame_bgr):
    from PIL import Image
    from rembg import new_session, remove
    global _SESSION
    if "_SESSION" not in globals():
        _SESSION = new_session("birefnet-general-lite")
    rgb = Image.fromarray(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
    return np.array(remove(rgb, session=_SESSION, only_mask=True))


def cut_clips(force):
    for name, (tag, f0, f1, cx) in CUT.items():
        out_a = os.path.join(PUB, "clips", f"{name}_a.webm")
        out_f = os.path.join(PUB, "clips", f"{name}.mp4")
        if not need(out_a, force) and not need(out_f, force):
            continue
        tmp = os.path.join(SCRATCH, "rm", "cut", name)
        os.makedirs(tmp, exist_ok=True)
        cap = cv2.VideoCapture(src(tag))
        cap.set(cv2.CAP_PROP_POS_FRAMES, f0)
        sw, sh = probe_size(src(tag))
        x0 = int(np.clip(cx - sh // 2, 0, sw - sh))
        for i, fi in enumerate(range(f0, f1 + 1)):
            ok, fr = cap.read()
            if not ok:
                break
            mp = os.path.join(MASKS, name, f"m_{fi:04d}.png")
            if os.path.exists(mp):
                m = cv2.imread(mp, 0)
            else:
                os.makedirs(os.path.dirname(mp), exist_ok=True)
                m = rembg_mask(fr)
                cv2.imwrite(mp, m)
            crop = fr[:, x0:x0 + sh].astype(np.float32)
            mc = m[:, x0:x0 + sh].astype(np.float32) / 255.0
            rgb = cv2.resize(crop, (S, S), interpolation=cv2.INTER_LANCZOS4)
            bl = cv2.GaussianBlur(rgb, (0, 0), 1.2)
            rgb = np.clip(rgb * 1.4 - bl * 0.4, 0, 255)
            a = refine_alpha(cv2.resize(mc, (S, S), interpolation=cv2.INTER_LINEAR))
            cv2.imwrite(os.path.join(tmp, f"f_{i:04d}.png"), rgb.astype(np.uint8))
            rgba = np.dstack([bleed(rgb, a), a * 255.0]).astype(np.uint8)
            cv2.imwrite(os.path.join(tmp, f"a_{i:04d}.png"), rgba)
        run(["ffmpeg", "-v", "error", "-y", "-framerate", "30", "-i", os.path.join(tmp, "a_%04d.png"),
             "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "16",
             "-auto-alt-ref", "0", "-row-mt", "1", "-g", "6", out_a])
        run(["ffmpeg", "-v", "error", "-y", "-framerate", "30", "-i", os.path.join(tmp, "f_%04d.png"),
             "-c:v", "libx264", "-preset", "slow", "-crf", "15", "-g", "6", "-pix_fmt", "yuv420p",
             "-movflags", "+faststart", out_f])
        print("cut-out", name, f1 - f0 + 1, "frames")


# ----------------------------------------------------------------------------- fan art
def fan_art(force):
    for i in (1, 2, 3):
        out = os.path.join(PUB, "img", f"fan{i}.png")
        if not need(out, force):
            continue
        im = cv2.imread(os.path.join(IMAGES, f"{i}.jpg")).astype(np.float32) / 255.0
        mp = os.path.join(MASKS, f"fan{i}", "mask.png")
        if os.path.exists(mp):
            m = cv2.imread(mp, 0).astype(np.float32) / 255.0
        else:
            os.makedirs(os.path.dirname(mp), exist_ok=True)
            m8 = rembg_mask((im * 255).astype(np.uint8))
            cv2.imwrite(mp, m8)
            m = m8.astype(np.float32) / 255.0
        k = 1.6                                         # upscale for camera push-ins
        im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_LANCZOS4)
        m = cv2.resize(m, (im.shape[1], im.shape[0]), interpolation=cv2.INTER_LINEAR)
        a = np.clip((m - 0.08) / 0.84, 0, 1)
        a = cv2.erode(a, np.ones((3, 3), np.uint8))
        a = cv2.GaussianBlur(a, (0, 0), 1.2)
        aa = np.maximum(a, 0.08)[..., None]
        col = np.clip((im - (1 - aa)) / aa, 0, 1)       # remove white contamination
        col = np.clip((col - 0.03) * 1.08, 0, 1)
        ys, xs = np.where(a > 0.02)
        y0, y1 = max(ys.min() - 12, 0), min(ys.max() + 12, a.shape[0])
        x0, x1 = max(xs.min() - 12, 0), min(xs.max() + 12, a.shape[1])
        rgba = np.dstack([bleed(col[y0:y1, x0:x1] * 255, a[y0:y1, x0:x1]), a[y0:y1, x0:x1] * 255])
        cv2.imwrite(out, rgba.astype(np.uint8))
        print("fan", i, rgba.shape)


# ----------------------------------------------------------------------------- textures
def fbm(seed, size, octaves=(3, 6, 12, 24, 48, 96, 192, 384), pers=0.58):
    rng = np.random.default_rng(seed)
    acc = np.zeros((size, size), np.float32)
    amp, tot = 1.0, 0.0
    for o in octaves:
        n = rng.random((o + 3, o + 3)).astype(np.float32)
        big = cv2.resize(n, (int(size * (o + 3) / o), int(size * (o + 3) / o)), interpolation=cv2.INTER_CUBIC)
        acc += amp * big[:size, :size]
        tot += amp
        amp *= pers
    acc /= tot
    lo, hi = np.percentile(acc, 1), np.percentile(acc, 99)
    return np.clip((acc - lo) / (hi - lo), 0, 1)


def sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def save_rgba(path, rgb01, a01):
    rgba = np.dstack([np.clip(rgb01, 0, 1) * 255, np.clip(a01, 0, 1) * 255]).astype(np.uint8)
    cv2.imwrite(path, rgba)


MAG_BGR = np.array([136, 0, 168], np.float32) / 255.0      # #A80088


def textures(force):
    d = os.path.join(PUB, "tex")
    if not need(os.path.join(d, "vignette.png"), force):
        return
    os.makedirs(d, exist_ok=True)
    N = S
    YY, XX = np.mgrid[0:N, 0:N].astype(np.float32)
    xn, yn = XX / N, YY / N
    f1, f2, f3 = fbm(11, N), fbm(23, N), fbm(37, N)
    f4 = fbm(41, N, octaves=(48, 96, 192, 384, 540))
    edge = np.minimum(np.minimum(xn, 1 - xn), np.minimum(yn, 1 - yn))
    border = np.clip(1.0 - edge / 0.30, 0, 1) ** 1.6
    g = f1 * 0.62 + border * 0.95 + (yn ** 3) * 0.25
    black = sstep(0.735, 0.765, g)
    rim = sstep(0.695, 0.725, g) - black
    sp = sstep(0.80, 0.83, f4) * sstep(0.35, 0.6, border + f1 * 0.3)
    black = np.clip(black + sp, 0, 1)
    zero = np.zeros((N, N, 3), np.float32)
    save_rgba(os.path.join(d, "frame_black.png"), zero, black)                 # grunge black frame
    save_rgba(os.path.join(d, "frame_rim.png"), zero + MAG_BGR, rim)           # magenta fringe
    paint = 0.5 + (f2 - 0.5) * 0.55 + (f4 - 0.5) * 0.35                         # overlay-blend paint
    cv2.imwrite(os.path.join(d, "paint.png"), (np.clip(paint, 0, 1) * 255).astype(np.uint8))
    # growth map for the B&W face: alpha = 1 at the right edge, 0 on the far left
    grow = f2 * 0.55 + xn * 0.95 + (f3 - 0.5) * 0.2
    gm = np.clip((grow - 0.15) / 1.45, 0, 1)
    save_rgba(os.path.join(d, "grow.png"), zero + MAG_BGR, gm)
    spots = sstep(0.62, 0.66, f3)
    save_rgba(os.path.join(d, "grow_spots.png"), zero, spots * np.clip(gm * 3 - 0.6, 0, 1))
    # magenta wedge for the sitting cut-out
    x0t, x1b = 0.40 * N, 1.03 * N
    right = ((XX - x0t) * (0.93 * N) - (x1b - x0t) * YY) / math.hypot(0.93 * N, x1b - x0t)
    lx0, lx1 = 0.08 * N, 0.50 * N
    left = ((XX - lx0) * N - (lx1 - lx0) * YY) / math.hypot(N, lx1 - lx0)
    left = left + (f1 - 0.5) * 270 + (f4 - 0.5) * 70
    wedge = sstep(-1.5, 1.5, -right) * sstep(-2.0, 2.0, left)
    wedge *= 1.0 - sstep(0.70, 0.73, f3 * 0.5 + yn * 0.62)
    wedge = np.clip(wedge - sstep(0.83, 0.86, f4) * sstep(0, 80, left) * 0.9, 0, 1)
    save_rgba(os.path.join(d, "wedge.png"), zero + MAG_BGR * (0.75 + 0.5 * paint[..., None]), wedge)
    # free-floating grunge blots for the 3D gallery (black ink splats)
    B = 900
    by, bx = np.mgrid[0:B, 0:B].astype(np.float32) / B
    for i in range(6):
        fa = fbm(100 + i, B, octaves=(4, 8, 16, 32, 64, 128, 256))
        fb = fbm(200 + i, B, octaves=(24, 48, 96, 192, 384))
        r = np.hypot(bx - 0.5, (by - 0.5) * (0.8 + 0.4 * (i % 2)))
        v = fa * 0.6 + (1 - r * 2.1) * 0.9
        a = sstep(0.52, 0.55, v)
        a = np.clip(a + sstep(0.84, 0.87, fb) * sstep(0.30, 0.45, v), 0, 1)     # spatter
        save_rgba(os.path.join(d, f"blot_{i}.png"), np.zeros((B, B, 3), np.float32), a)
    # dithered vignette (CSS gradients band in 8 bit on dark footage)
    V = 1080
    vy, vx = np.mgrid[0:V, 0:V].astype(np.float32)
    r = np.hypot((vx + 0.5 - V / 2) / (0.72 * V), (vy + 0.5 - V / 2) / (0.72 * V))
    va = np.clip((r - 0.45) / 0.55, 0, 1) ** 1.15
    dith = np.random.default_rng(9).random((V, V)).astype(np.float32)
    rgba = np.zeros((V, V, 4), np.uint8)
    rgba[..., 3] = np.clip(np.floor(va * 255 + dith), 0, 255).astype(np.uint8)
    cv2.imwrite(os.path.join(d, "vignette.png"), rgba)
    # film grain tiles (overlay blend, mid-grey = neutral)
    rng = np.random.default_rng(5)
    for i in range(6):
        gr = 0.5 + rng.normal(0, 0.16, (540, 540)).astype(np.float32)
        cv2.imwrite(os.path.join(d, f"grain_{i}.png"), (np.clip(gr, 0, 1) * 255).astype(np.uint8))
    print("textures done")


# ----------------------------------------------------------------------------- palettes
def palette_of(img_bgr, alpha=None, k=4):
    px = img_bgr.reshape(-1, 3).astype(np.float32)
    if alpha is not None:
        px = px[alpha.reshape(-1) > 0.5]
    hsv = cv2.cvtColor(px.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_BGR2HSV).reshape(-1, 3)
    px = px[(hsv[:, 2] > 40)]                                 # ignore near-black
    rng = np.random.default_rng(0)
    px = px[rng.choice(len(px), min(len(px), 40000), replace=False)]
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.5)
    _, lab, cen = cv2.kmeans(px, k + 2, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    cnt = np.bincount(lab.ravel(), minlength=k + 2)
    cen = cen[np.argsort(-cnt)][:k]
    hsv = cv2.cvtColor(cen.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(np.float32)
    hsv[:, 1] = np.clip(hsv[:, 1] * 1.35 + 20, 0, 255)            # swatches read as paint chips
    hsv[:, 2] = np.clip(hsv[:, 2] * 1.15 + 15, 0, 255)
    cen = cv2.cvtColor(hsv.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_HSV2BGR).reshape(-1, 3)
    cen = sorted(cen.tolist(), key=lambda c: cv2.cvtColor(np.uint8([[c]]), cv2.COLOR_BGR2HSV)[0, 0, 0])
    return ["#%02X%02X%02X" % (int(c[2]), int(c[1]), int(c[0])) for c in cen]


def palettes(force):
    out = os.path.join(ROOT, "src", "palettes.json")
    if not need(out, force):
        return
    pal = {}
    for name in list(LIVE) + list(CUT):
        p = os.path.join(PUB, "clips", f"{name}.mp4")
        cap = cv2.VideoCapture(p)
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) // 2)
        ok, fr = cap.read()
        pal[name] = palette_of(fr)
    for i in (1, 2, 3):
        im = cv2.imread(os.path.join(PUB, "img", f"fan{i}.png"), cv2.IMREAD_UNCHANGED)
        pal[f"fan{i}"] = palette_of(im[..., :3], im[..., 3] / 255.0)
    with open(out, "w") as fh:
        json.dump(pal, fh, indent=1)
    print("palettes", pal)


def fonts(force):
    out = os.path.join(PUB, "fonts")
    os.makedirs(out, exist_ok=True)
    base = os.path.join(ROOT, "node_modules", "@fontsource", "inter", "files")
    for w in (400, 600, 800):
        fn = f"inter-latin-{w}-normal.woff2"
        dst = os.path.join(out, fn)
        if need(dst, force):
            run(["cp", os.path.join(base, fn), dst])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    audio(args.force)
    live_clips(args.force)
    cut_clips(args.force)
    fan_art(args.force)
    textures(args.force)
    palettes(args.force)
    fonts(args.force)


if __name__ == "__main__":
    main()
