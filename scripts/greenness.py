#!/usr/bin/env python3
"""Green-cover estimate for Bahir Dar from the delivered capture's view-ready RGB.

    python3 scripts/greenness.py

The multispectral bands are LZW-compressed and need `imagecodecs`; this uses the
view-ready RGB instead and computes the Excess Green index (2G − R − B), which is
a vegetation proxy rather than a calibrated NDVI. Good enough for a land-cover
share; not for anything quantitative about biomass.

Reads  data/imagery/bahir-dar-2026-12-11.jpg   (written by prepare_imagery.py)
Writes data/imagery/greenness.json + greenness.png
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
IMG = ROOT / "data" / "imagery" / "bahir-dar-2026-12-11.jpg"
OUT = ROOT / "data" / "imagery"


def main() -> int:
    rgb = np.asarray(Image.open(IMG).convert("RGB"), dtype="float32") / 255.0
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]

    exg = 2 * g - r - b                     # excess green, range roughly −1..2
    # water: bright in the capture but low green and low red
    brightness = (r + g + b) / 3

    veg = (exg > 0.06) & (g > 0.18)
    built = ~veg   # water is not separable from vegetation without NIR

    stats = {
        "bbox": [37.355, 11.555, 37.435, 11.635],
        "pixels": int(veg.size),
        "vegetated_pct": round(float(veg.mean() * 100), 1),
        "other_pct": round(float(built.mean() * 100), 1),
        "mean_exg": round(float(exg.mean()), 3),
        "index": "Excess Green (2G - R - B), proxy for vegetation; not calibrated NDVI",
        "note": "Water and vegetation need NIR (B08) to separate; install imagecodecs to read the multispectral COG",
        "source": "SkyFi / Sentinel-2C view-ready RGB, 2026-12-11T08:06Z, 10 m",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "greenness.json").write_text(json.dumps(stats, indent=1))

    out = np.zeros((*exg.shape, 3), dtype="uint8")
    out[veg] = (58, 138, 84)
    out[built] = (120, 110, 96)
    Image.fromarray(out).resize((900, int(900 * out.shape[0] / out.shape[1])), Image.LANCZOS).save(OUT / "greenness.png")

    print(json.dumps(stats, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
