#!/usr/bin/env python3
"""Merge Microsoft footprints with OSM, preferring OSM where they overlap.

Microsoft's GlobalMLBuildingFootprints cover Bahir Dar far more densely than
OSM, but carry no heights. OSM is sparser yet has the occasional height tag.
So: keep every OSM building, and add Microsoft buildings whose centroid does
not fall inside an existing OSM footprint.

    python3 scripts/merge_footprints.py

Inputs : data/buildings_osm.geojson, data/ms/*.csv.gz
Output : data/buildings.geojson
"""

from __future__ import annotations

import gzip
import json
import math
from pathlib import Path

BBOX = (37.355, 11.555, 37.435, 11.635)
CELL = 0.002  # ~200 m spatial hash cell

ROOT = Path(__file__).resolve().parent.parent
OSM = ROOT / "data" / "buildings_osm.geojson"
MS = ROOT / "data" / "ms"
OUT = ROOT / "data" / "buildings.geojson"


def bbox_of(ring):
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    return min(xs), min(ys), max(xs), max(ys)


def point_in_ring(x, y, ring) -> bool:
    inside = False
    n = len(ring)
    for i in range(n - 1):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[i + 1][0], ring[i + 1][1]
        if (y1 > y) != (y2 > y):
            xin = (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1
            if x < xin:
                inside = not inside
    return inside


def main() -> int:
    osm = json.loads(OSM.read_text())["features"]

    index: dict[tuple[int, int], list[dict]] = {}
    for f in osm:
        ring = f["geometry"]["coordinates"][0]
        w, s, e, n = bbox_of(ring)
        for cx in range(int(w // CELL), int(e // CELL) + 1):
            for cy in range(int(s // CELL), int(n // CELL) + 1):
                index.setdefault((cx, cy), []).append(f)

    added = skipped = 0
    for path in sorted(MS.glob("*.csv.gz")):
        with gzip.open(path, "rt", errors="replace") as fh:
            for line in fh:
                try:
                    feat = json.loads(line)
                except Exception:
                    continue
                geom = feat.get("geometry") or {}
                if geom.get("type") != "Polygon":
                    continue
                ring = geom["coordinates"][0]
                if len(ring) < 4:
                    continue
                xs = [p[0] for p in ring]
                ys = [p[1] for p in ring]
                cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
                if not (BBOX[0] <= cx <= BBOX[2] and BBOX[1] <= cy <= BBOX[3]):
                    continue

                covered = False
                for f in index.get((int(cx // CELL), int(cy // CELL)), []):
                    if point_in_ring(cx, cy, f["geometry"]["coordinates"][0]):
                        covered = True
                        break
                if covered:
                    skipped += 1
                    continue

                osm.append({
                    "type": "Feature",
                    "geometry": {"type": "Polygon", "coordinates": [ring]},
                    "properties": {
                        "osm_id": None, "building": "yes", "name": None, "levels": None,
                        "height": 6.4, "height_source": "estimated", "source": "microsoft",
                    },
                })
                added += 1

    for f in osm:
        f["properties"].setdefault("source", "osm")

    OUT.write_text(json.dumps({"type": "FeatureCollection", "features": osm}, separators=(",", ":")))
    print(f"OSM {len(osm) - added} + Microsoft {added} (skipped {skipped} overlapping) = {len(osm)} buildings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
