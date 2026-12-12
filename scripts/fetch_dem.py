#!/usr/bin/env python3
"""Fetch terrain for the Bahir Dar bbox and write a compact heightmap.

Source: AWS Terrain Tiles (Terrarium PNG), derived from Copernicus DEM / SRTM.
https://registry.opendata.aws/terrain-tiles/

    python3 scripts/fetch_dem.py

Writes data/terrain.json:
    { "bbox": [...], "width": W, "height": H, "min": m, "max": m, "heights": [...] }

Heights are metres above sea level, row-major from north to south.
"""

from __future__ import annotations

import io
import json
import math
import urllib.request
from pathlib import Path

from PIL import Image

BBOX = (37.355, 11.555, 37.435, 11.635)  # west, south, east, north
ZOOM = 13            # ~19 m/px at this latitude
GRID = 192           # output resolution (samples per side)
URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "terrain.json"


def deg2num(lat: float, lon: float, z: int) -> tuple[float, float]:
    n = 2 ** z
    x = (lon + 180.0) / 360.0 * n
    y = (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n
    return x, y


def main() -> int:
    w, s, e, n = BBOX
    x0f, y0f = deg2num(n, w, ZOOM)   # north-west
    x1f, y1f = deg2num(s, e, ZOOM)   # south-east
    x0, y0, x1, y1 = math.floor(x0f), math.floor(y0f), math.floor(x1f), math.floor(y1f)
    print(f"tiles x {x0}..{x1}  y {y0}..{y1}  ({(x1-x0+1)*(y1-y0+1)} tiles)")

    W = (x1 - x0 + 1) * 256
    H = (y1 - y0 + 1) * 256
    mosaic = Image.new("RGB", (W, H))

    for ty in range(y0, y1 + 1):
        for tx in range(x0, x1 + 1):
            url = URL.format(z=ZOOM, x=tx, y=ty)
            req = urllib.request.Request(url, headers={"User-Agent": "bahir-dar-3d/0.2"})
            with urllib.request.urlopen(req, timeout=90) as r:
                img = Image.open(io.BytesIO(r.read())).convert("RGB")
            mosaic.paste(img, ((tx - x0) * 256, (ty - y0) * 256))
            print(f"  {tx},{ty}", flush=True)

    # crop to the exact bbox in pixel space
    px0 = (x0f - x0) * 256
    px1 = (x1f - x0) * 256
    py0 = (y0f - y0) * 256
    py1 = (y1f - y0) * 256
    crop = mosaic.crop((round(px0), round(py0), round(px1), round(py1)))
    crop = crop.resize((GRID, GRID), Image.BILINEAR)

    heights = []
    lo, hi = 10**9, -10**9
    px = crop.load()
    for j in range(GRID):
        for i in range(GRID):
            r, g, b = px[i, j]
            h = (r * 256.0 + g + b / 256.0) - 32768.0
            heights.append(round(h, 1))
            lo, hi = min(lo, h), max(hi, h)

    # 3×3 median filter: removes single-pixel outliers from tile seams and voids
    grid = [heights[j * GRID + (i)] for j in range(GRID) for i in range(GRID)]
    smooth = list(grid)
    for j in range(GRID):
        for i in range(GRID):
            win = []
            for dj in (-1, 0, 1):
                for di in (-1, 0, 1):
                    jj, ii = j + dj, i + di
                    if 0 <= jj < GRID and 0 <= ii < GRID:
                        win.append(grid[jj * GRID + ii])
            win.sort()
            smooth[j * GRID + i] = win[len(win) // 2]
    heights = smooth
    lo, hi = min(heights), max(heights)

    OUT.write_text(json.dumps({
        "bbox": BBOX, "zoom": ZOOM, "width": GRID, "height": GRID,
        "min": round(lo, 1), "max": round(hi, 1), "heights": heights,
    }))
    print(f"terrain {GRID}×{GRID}, elevation {lo:.0f}–{hi:.0f} m → {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
