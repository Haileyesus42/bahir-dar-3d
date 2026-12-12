#!/usr/bin/env python3
"""Stream Google Open Buildings for the Bahir Dar bbox and keep what is inside.

Google's v3 release is organised by S2 level-6 cell; Bahir Dar sits in cell
`1645`, a 139 MB gzipped CSV. This streams and filters it rather than storing
the whole file.

    python3 scripts/fetch_open_buildings.py

Source: Google Open Buildings v3 (CC BY 4.0 / ODbL per Google's terms).
Output: data/google/bahir-dar-buildings.geojson
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import re
import sys
import urllib.request
from pathlib import Path

URL = ("https://storage.googleapis.com/open-buildings-data/v3/"
       "polygons_s2_level_6_gzip_no_header/1645_buildings.csv.gz")
BBOX = (37.355, 11.555, 37.435, 11.635)
MIN_CONFIDENCE = 0.70

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "google" / "bahir-dar-buildings.geojson"

COORD = re.compile(r"(-?\d+\.\d+)\s+(-?\d+\.\d+)")


def wkt_ring(wkt: str):
    return [[float(a), float(b)] for a, b in COORD.findall(wkt)]


def main() -> int:
    w, s, e, n = BBOX
    kept = 0
    seen = 0
    features = []

    req = urllib.request.Request(URL, headers={"User-Agent": "bahir-dar-3d/0.4"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        raw = gzip.GzipFile(fileobj=resp)
        stream = io.TextIOWrapper(raw, encoding="utf-8", errors="replace")
        reader = csv.reader(stream)
        for row in reader:
            seen += 1
            if seen % 500000 == 0:
                print(f"  {seen:,} rows, {kept:,} kept", flush=True)
            if len(row) < 5:
                continue
            try:
                lat, lon = float(row[0]), float(row[1])
                area = float(row[2]); conf = float(row[3])
            except ValueError:
                continue
            if not (s <= lat <= n and w <= lon <= e) or conf < MIN_CONFIDENCE:
                continue
            ring = wkt_ring(row[4])
            if len(ring) < 4:
                continue
            if ring[0] != ring[-1]:
                ring.append(ring[0])
            features.append({
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [ring]},
                "properties": {"area_m2": round(area, 1), "confidence": conf, "source": "google"},
            })
            kept += 1

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")))
    print(f"{seen:,} rows scanned · {kept:,} buildings kept → {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
