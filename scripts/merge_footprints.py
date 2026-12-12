#!/usr/bin/env python3
"""Merge OSM, Microsoft and Google footprints, preferring the earlier source.

Order of authority: OSM (has some heights) → Microsoft → Google Open Buildings
(densest). A footprint is only added if its centroid does not already fall
inside one from a higher-priority source.

    python3 scripts/merge_footprints.py

Inputs : data/buildings_osm.geojson, data/ms/*.csv.gz, data/google/*.geojson
Output : data/buildings.geojson
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

BBOX = (37.355, 11.555, 37.435, 11.635)
CELL = 0.002  # ~200 m spatial hash

ROOT = Path(__file__).resolve().parent.parent
OSM = ROOT / "data" / "buildings_osm.geojson"
MS = ROOT / "data" / "ms"
GOOGLE = ROOT / "data" / "google"
OUT = ROOT / "data" / "buildings.geojson"

DEFAULT_H = 4.6


def bbox_of(ring):
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    return min(xs), min(ys), max(xs), max(ys)


def point_in_ring(x, y, ring) -> bool:
    inside = False
    for i in range(len(ring) - 1):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[i + 1][0], ring[i + 1][1]
        if (y1 > y) != (y2 > y):
            xin = (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1
            if x < xin:
                inside = not inside
    return inside


def index_add(index, feature):
    ring = feature["geometry"]["coordinates"][0]
    w, s, e, n = bbox_of(ring)
    for cx in range(int(w // CELL), int(e // CELL) + 1):
        for cy in range(int(s // CELL), int(n // CELL) + 1):
            index.setdefault((cx, cy), []).append(feature)


def covered(index, cx, cy) -> bool:
    for f in index.get((int(cx // CELL), int(cy // CELL)), []):
        if point_in_ring(cx, cy, f["geometry"]["coordinates"][0]):
            return True
    return False


def main() -> int:
    features = json.loads(OSM.read_text())["features"]
    for f in features:
        f["properties"].setdefault("source", "osm")

    index: dict = {}
    for f in features:
        index_add(index, f)

    added_ms = 0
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
                cx = sum(p[0] for p in ring) / len(ring)
                cy = sum(p[1] for p in ring) / len(ring)
                if not (BBOX[0] <= cx <= BBOX[2] and BBOX[1] <= cy <= BBOX[3]):
                    continue
                if covered(index, cx, cy):
                    continue
                new = {
                    "type": "Feature",
                    "geometry": {"type": "Polygon", "coordinates": [ring]},
                    "properties": {"osm_id": None, "building": "yes", "height": DEFAULT_H,
                                   "height_source": "estimated", "source": "microsoft"},
                }
                features.append(new)
                index_add(index, new)
                added_ms += 1

    added_g = 0
    for path in sorted(GOOGLE.glob("*.geojson")):
        for feat in json.loads(path.read_text())["features"]:
            ring = feat["geometry"]["coordinates"][0]
            cx = sum(p[0] for p in ring[:-1]) / max(1, len(ring) - 1)
            cy = sum(p[1] for p in ring[:-1]) / max(1, len(ring) - 1)
            if covered(index, cx, cy):
                continue
            new = {
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [ring]},
                "properties": {
                    "osm_id": None, "building": "yes", "height": DEFAULT_H,
                    "height_source": "estimated", "source": "google",
                },
            }
            features.append(new)
            index_add(index, new)
            added_g += 1

    # keep the payload small: 5 decimals is ~1 m at this latitude, and the
    # viewer only needs geometry + the height model
    slim = []
    for f in features:
        ring = [[round(x, 5), round(y, 5)] for x, y in f["geometry"]["coordinates"][0]]
        slim.append({
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": [ring]},
            "properties": {
                "building": f["properties"].get("building") or "yes",
                "height": f["properties"].get("height"),
                "height_source": f["properties"].get("height_source", "estimated"),
                "source": f["properties"].get("source", "osm"),
            },
        })
    OUT.write_text(json.dumps({"type": "FeatureCollection", "features": slim}, separators=(",", ":")))

    # compact form for the browser: integer offsets in 1e-5 degrees (~1.1 m)
    origin = [BBOX[0], BBOX[1]]
    step = 1e-5
    srcs = ["osm", "microsoft", "google"]
    rows = []
    for f in features:
        ring = f["geometry"]["coordinates"][0]
        pts = [[round((x - origin[0]) / step), round((y - origin[1]) / step)] for x, y in ring]
        h = f["properties"].get("height") or DEFAULT_H
        mapped = 1 if f["properties"].get("height_source") == "osm" else 0
        rows.append([round(float(h), 1), srcs.index(f["properties"].get("source", "osm")), pts, mapped])
    (ROOT / "data" / "buildings.json").write_text(json.dumps({
        "origin": origin, "step": step, "sources": srcs, "features": rows,
    }, separators=(",", ":")))
    print("compact →", (ROOT / "data" / "buildings.json").stat().st_size / 1e6, "MB")
    print(f"OSM {len(features) - added_ms - added_g} + Microsoft {added_ms} + Google {added_g} = {len(features)} buildings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
