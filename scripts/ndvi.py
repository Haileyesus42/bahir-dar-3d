#!/usr/bin/env python3
"""NDVI and vegetation share for Bahir Dar from the delivered Sentinel-2 capture.

    PYTHONPATH=../.pylibs python3 scripts/ndvi.py ~/Downloads/SkyFi_<order>/

Reads the 12-band multispectral COG, picks B04 (red) and B08 (NIR), crops to
the model bbox, and writes:

    data/imagery/ndvi.png          (colour-mapped, local only)
    data/imagery/ndvi.json         (statistics)

The delivery is licensed to the buyer; only the aggregate numbers should be
published.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pathlib import Path as _P
import sys as _sys
_sys.path.insert(0, str(_P(__file__).resolve().parent.parent.parent / ".pylibs"))

import numpy as np
import tifffile
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "imagery"
BBOX = (37.355, 11.555, 37.435, 11.635)


def crop_to_bbox(arr: np.ndarray, meta: dict, bbox) -> np.ndarray:
    """Crop the array using the same corner mapping as prepare_imagery.py."""
    from importlib.machinery import SourceFileLoader
    prep = SourceFileLoader("prep", str(ROOT / "scripts" / "prepare_imagery.py")).load_module()
    t = meta["assets"]["cog"]["proj:transform"]
    w, h = meta["assets"]["cog"]["proj:shape"][1], meta["assets"]["cog"]["proj:shape"][0]
    x0, y0 = t[2], t[5]
    corners = [prep.utm_to_wgs84(x0, y0), prep.utm_to_wgs84(x0 + w * 10, y0),
               prep.utm_to_wgs84(x0, y0 - h * 10), prep.utm_to_wgs84(x0 + w * 10, y0 - h * 10)]
    lons = [c[0] for c in corners]; lats = [c[1] for c in corners]
    west, east, south, north = min(lons), max(lons), min(lats), max(lats)
    pw, ps, pe, pn = bbox
    c0 = int((pw - west) / (east - west) * w); c1 = int((pe - west) / (east - west) * w)
    r0 = int((north - pn) / (north - south) * h); r1 = int((north - ps) / (north - south) * h)
    return arr[r0:r1, c0:c1]


def main(src: str) -> int:
    src_dir = Path(src)
    meta = json.loads(next(src_dir.glob("*metadata-item.json")).read_text())
    bands = [b["name"] for b in meta["assets"]["cog"]["bands"]]
    red_i, nir_i = bands.index("B04"), bands.index("B08")

    tif = next(src_dir.glob("*MULTISPECTRAL*.tif"))
    print("reading", tif.name)
    cube = tifffile.imread(tif)                      # H x W x 12, uint16, reflectance*10000
    red = crop_to_bbox(cube[..., red_i].astype("float32"), meta, BBOX)
    nir = crop_to_bbox(cube[..., nir_i].astype("float32"), meta, BBOX)

    denom = nir + red
    ndvi = np.where(denom > 0, (nir - red) / np.maximum(denom, 1e-6), 0.0)
    ndvi = np.clip(ndvi, -1, 1)

    veg = ndvi > 0.30
    water = ndvi < 0.0
    stats = {
        "bbox": list(BBOX),
        "pixels": int(ndvi.size),
        "ndvi_mean": round(float(ndvi.mean()), 3),
        "vegetated_pct": round(float(veg.mean() * 100), 1),
        "water_pct": round(float(water.mean() * 100), 1),
        "bare_or_built_pct": round(float(((ndvi >= 0.0) & (ndvi <= 0.30)).mean() * 100), 1),
        "source": "SkyFi / Sentinel-2C, 2026-12-11T08:06Z",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "ndvi.json").write_text(json.dumps(stats, indent=1))
    np.save(OUT / "ndvi_mask.npy", veg)          # local only: licensed source

    # discrete classes read better than a continuous ramp
    rgb = np.zeros((*ndvi.shape, 3), dtype=np.uint8)
    rgb[ndvi < 0.0] = (32, 84, 132)                     # water
    bare = (ndvi >= 0.0) & (ndvi < 0.20)
    rgb[bare] = (150, 138, 116)                          # bare / built
    sparse = (ndvi >= 0.20) & (ndvi < 0.45)
    rgb[sparse] = (118, 158, 92)                         # sparse vegetation
    dense = ndvi >= 0.45
    rgb[dense] = (40, 112, 60)                           # dense vegetation
    img = Image.fromarray(rgb).resize((900, int(900 * rgb.shape[0] / rgb.shape[1])), Image.LANCZOS)
    img.save(OUT / "ndvi.png")

    print(json.dumps(stats, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
