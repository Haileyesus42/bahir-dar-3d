#!/usr/bin/env python3
"""Stitch an OpenStreetMap raster basemap for the model bbox.

OSM tiles are ODbL and can be used with attribution; this pulls a small z13
grid (a few dozen tiles, well inside the tile usage policy) and writes one
JPEG the viewer can drape when the licensed capture is unavailable.

    python3 scripts/fetch_osm_basemap.py

Output: data/basemap.jpg + data/basemap.json
"""

from __future__ import annotations

import io
import json
import math
import time
import urllib.request
from pathlib import Path

from PIL import Image

BBOX = (37.355, 11.555, 37.435, 11.635)
ZOOM = 14
URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
UA = "bahir-dar-3d/0.3 (portfolio; haileyesusmengistu42@gmail.com)"

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data"


def deg2num(lat, lon, z):
    n = 2 ** z
    return ((lon + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)


def main() -> int:
    w, s, e, n = BBOX
    x0f, y0f = deg2num(n, w, ZOOM)
    x1f, y1f = deg2num(s, e, ZOOM)
    x0, y0, x1, y1 = int(x0f), int(y0f), int(x1f), int(y1f)
    print(f"tiles {x0}..{x1} × {y0}..{y1} ({(x1-x0+1)*(y1-y0+1)})")

    W, H = (x1 - x0 + 1) * 256, (y1 - y0 + 1) * 256
    canvas = Image.new("RGB", (W, H), "#0b1620")
    for ty in range(y0, y1 + 1):
        for tx in range(x0, x1 + 1):
            req = urllib.request.Request(URL.format(z=ZOOM, x=tx, y=ty), headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                tile = Image.open(io.BytesIO(r.read())).convert("RGB")
            canvas.paste(tile, ((tx - x0) * 256, (ty - y0) * 256))
            time.sleep(0.12)
        print("  row", ty, flush=True)

    crop = canvas.crop((round((x0f - x0) * 256), round((y0f - y0) * 256),
                        round((x1f - x0) * 256), round((y1f - y0) * 256)))
    crop = crop.resize((1400, int(1400 * crop.height / crop.width)), Image.LANCZOS)
    crop.save(OUT / "basemap.jpg", quality=84, optimize=True, progressive=True)
    (OUT / "basemap.json").write_text(json.dumps({
        "bbox": list(BBOX), "zoom": ZOOM, "attribution": "© OpenStreetMap contributors (ODbL)",
    }, indent=1))
    print("wrote", crop.size, "→ data/basemap.jpg")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
