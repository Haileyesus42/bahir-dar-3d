#!/usr/bin/env python3
"""Prepare the SkyFi / Sentinel-2 capture as a texture for the 3D model.

Reads the delivered STAC metadata + view-ready GeoTIFF, crops to the model
bbox, and writes:

    data/imagery/bahir-dar-2026-12-11.jpg
    data/imagery/imagery.json      (bbox, capture time, sun angles)

    python3 scripts/prepare_imagery.py path/to/unzipped/skyfi-dir
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "imagery"
BBOX = (37.355, 11.555, 37.435, 11.635)

# UTM 37N
A = 6378137.0
F = 1 / 298.257223563
K0 = 0.9996
E0 = 500000.0


def utm_to_wgs84(easting: float, northing: float) -> tuple[float, float]:
    """Inverse transverse Mercator (USGS series), zone 37 -> central meridian 39°."""
    e2 = F * (2 - F)
    ep2 = e2 / (1 - e2)
    x = easting - E0
    y = northing
    m = y / K0
    mu = m / (A * (1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256))
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    phi1 = (mu + (3 * e1 / 2 - 27 * e1 ** 3 / 32) * math.sin(2 * mu)
            + (21 * e1 ** 2 / 16 - 55 * e1 ** 4 / 32) * math.sin(4 * mu)
            + (151 * e1 ** 3 / 96) * math.sin(6 * mu)
            + (1097 * e1 ** 4 / 512) * math.sin(8 * mu))
    sin1, cos1, tan1 = math.sin(phi1), math.cos(phi1), math.tan(phi1)
    c1 = ep2 * cos1 ** 2
    t1 = tan1 ** 2
    n1 = A / math.sqrt(1 - e2 * sin1 ** 2)
    r1 = A * (1 - e2) / (1 - e2 * sin1 ** 2) ** 1.5
    d = x / (n1 * K0)
    lat = phi1 - (n1 * tan1 / r1) * (
        d ** 2 / 2
        - (5 + 3 * t1 + 10 * c1 - 4 * c1 ** 2 - 9 * ep2) * d ** 4 / 24
        + (61 + 90 * t1 + 298 * c1 + 45 * t1 ** 2 - 252 * ep2 - 3 * c1 ** 2) * d ** 6 / 720
    )
    lon0 = math.radians(39.0)
    lon = lon0 + (
        d
        - (1 + 2 * t1 + c1) * d ** 3 / 6
        + (5 - 2 * c1 + 28 * t1 - 3 * c1 ** 2 + 8 * ep2 + 24 * t1 ** 2) * d ** 5 / 120
    ) / cos1
    return math.degrees(lon), math.degrees(lat)


def main(src: str) -> int:
    src_dir = Path(src)
    meta_path = next(src_dir.glob("*metadata-item.json"))
    meta = json.loads(meta_path.read_text())
    cog = meta["assets"]["cog"]
    transform = cog["proj:transform"]           # [sx, 0, x0, 0, -sy, y0]
    width, height = cog["proj:shape"][1], cog["proj:shape"][0]

    tif = src_dir / Path(meta["assets"]["visual"]["href"]).name
    img = Image.open(tif).convert("RGB")

    sx, x0 = transform[0], transform[2]
    y_origin = transform[5]

    corners = {
        (0, 0): utm_to_wgs84(x0, y_origin),
        (width, 0): utm_to_wgs84(x0 + width * sx, y_origin),
        (0, height): utm_to_wgs84(x0, y_origin - height * 10),
        (width, height): utm_to_wgs84(x0 + width * sx, y_origin - height * 10),
    }
    lons = [c[0] for c in corners.values()]
    lats = [c[1] for c in corners.values()]
    west, east, south, north = min(lons), max(lons), min(lats), max(lats)

    w, s, e, n = BBOX
    px0 = (w - west) / (east - west) * width
    px1 = (e - west) / (east - west) * width
    py0 = (north - n) / (north - south) * height
    py1 = (north - s) / (north - south) * height

    crop = img.crop((max(0, int(px0)), max(0, int(py0)), min(width, int(px1)), min(height, int(py1))))
    crop = crop.resize((1400, int(1400 * crop.height / crop.width)), Image.LANCZOS)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    crop.save(OUT_DIR / "bahir-dar-2026-12-11.jpg", quality=86, optimize=True, progressive=True)

    props = meta["properties"]
    (OUT_DIR / "imagery.json").write_text(json.dumps({
        "bbox": [w, s, e, n],
        "source": "SkyFi / Sentinel-2C MSI, 10 m, view-ready",
        "datetime": props["datetime"],
        "sun_elevation_deg": props["view:sun_elevation"],
        "sun_azimuth_deg": props["view:sun_azimuth"],
        "off_nadir_deg": props["view:off_nadir"],
        "cloud_cover_pct": props["eo:cloud_cover"],
        "crs": props["proj:code"],
    }, indent=1))

    print(f"imagery {crop.size} → data/imagery/ · capture {props['datetime']} · "
          f"sun {props['view:sun_elevation']:.1f}° az {props['view:sun_azimuth']:.1f}°")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
