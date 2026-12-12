#!/usr/bin/env python3
"""contact sheet of rendered stills: sheet.py <dir> <out.png> [cols]"""
import glob, os, sys
import cv2, numpy as np
d, out = sys.argv[1], sys.argv[2]
cols = int(sys.argv[3]) if len(sys.argv) > 3 else 6
tiles = []
for p in sorted(glob.glob(os.path.join(d, "f_*.png"))):
    f = int(os.path.basename(p)[2:6])
    im = cv2.resize(cv2.imread(p), (360, 360), interpolation=cv2.INTER_AREA)
    for c, th in (((0, 0, 0), 3), ((0, 255, 255), 1)):
        cv2.putText(im, f"{f} {f/60:.3f}s", (6, 350), cv2.FONT_HERSHEY_SIMPLEX, 0.55, c, th)
    tiles.append(im)
while len(tiles) % cols:
    tiles.append(np.zeros_like(tiles[0]))
cv2.imwrite(out, np.vstack([np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]))
