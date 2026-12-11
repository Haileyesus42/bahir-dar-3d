#!/usr/bin/env python3
"""Download Bahir Dar building footprints from OpenStreetMap and write GeoJSON.

The public OSM API caps a single request at 50,000 nodes, so the area is split
into a grid of tiles; a tile that is still too large is quartered recursively.

Output: data/buildings.geojson  — polygon features with height attributes.

Data © OpenStreetMap contributors, available under the ODbL.
"""

from __future__ import annotations

import json
import math
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

# Bahir Dar, Ethiopia. Roughly 14 km across, city plus the lake shore.
BBOX = (37.355, 11.555, 37.435, 11.635)  # Bahir Dar urban area, west/south/east/north
TILE_DEG = 0.02
API = "https://api.openstreetmap.org/api/0.6/map?bbox={w},{s},{e},{n}"
UA = "bahir-dar-3d/0.1 (portfolio project; contact: haileyesusmengistu42@gmail.com)"
SLEEP = 0.4  # be polite to the OSM API

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "buildings.geojson"
CACHE = ROOT / "data" / "raw"

EARTH_R = 6378137.0


def fetch(w: float, s: float, e: float, n: float, depth: int = 0) -> list[ET.Element]:
    """Return <way> elements for a bbox, subdividing if the API rejects it."""
    key = CACHE / f"{w:.4f}_{s:.4f}_{e:.4f}_{n:.4f}.xml"
    if not key.exists():
        url = API.format(w=w, s=s, e=e, n=n)
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                key.parent.mkdir(parents=True, exist_ok=True)
                key.write_bytes(r.read())
            time.sleep(SLEEP)
        except urllib.error.HTTPError as err:
            body = err.read().decode(errors="replace")[:200]
            if err.code == 400 and "too many nodes" in body and depth < 3:
                mw, ms = (w + e) / 2, (s + n) / 2
                return (
                    fetch(w, s, mw, ms, depth + 1)
                    + fetch(mw, s, e, ms, depth + 1)
                    + fetch(w, ms, mw, n, depth + 1)
                    + fetch(mw, ms, e, n, depth + 1)
                )
            print(f"  HTTP {err.code} for {w},{s},{e},{n}: {body}", file=sys.stderr)
            return []
    root = ET.fromstring(key.read_bytes())
    return root.findall("way")


def main() -> int:
    w0, s0, e0, n0 = BBOX
    nx = max(1, math.ceil((e0 - w0) / TILE_DEG))
    ny = max(1, math.ceil((n0 - s0) / TILE_DEG))
    print(f"tiling {nx}×{ny} = {nx*ny} tiles over {BBOX}")

    nodes: dict[str, tuple[float, float]] = {}
    ways: list[ET.Element] = []
    for iy in range(ny):
        for ix in range(nx):
            w = w0 + ix * TILE_DEG
            s = s0 + iy * TILE_DEG
            e = min(w + TILE_DEG, e0)
            n = min(s + TILE_DEG, n0)
            print(f"  tile {ix+1}/{nx} {iy+1}/{ny}", flush=True)
            for way in fetch(w, s, e, n):
                tags = {t.get("k"): t.get("v") for t in way.findall("tag")}
                if "building" not in tags:
                    continue
                ways.append(way)
                for nd in way.findall("nd"):
                    nodes.setdefault(nd.get("ref"), (0.0, 0.0))

    # Second pass: node coordinates. The tile responses already carry them,
    # so re-read every cached file and keep the node lookup.
    for f in CACHE.glob("*.xml"):
        for node in ET.fromstring(f.read_bytes()).findall("node"):
            ref = node.get("id")
            if ref in nodes:
                nodes[ref] = (float(node.get("lon")), float(node.get("lat")))

    features = []
    for way in ways:
        refs = [nd.get("ref") for nd in way.findall("nd")]
        ring = [nodes[r] for r in refs if r in nodes and nodes[r] != (0.0, 0.0)]
        if len(ring) < 4:
            continue
        if ring[0] != ring[-1]:
            ring.append(ring[0])
        tags = {t.get("k"): t.get("v") for t in way.findall("tag")}

        height = tags.get("height")
        levels = tags.get("building:levels")
        try:
            h = float(str(height).split()[0]) if height else (float(levels) * 3.2 if levels else None)
        except ValueError:
            h = None

        features.append({
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": [ring]},
            "properties": {
                "osm_id": way.get("id"),
                "building": tags.get("building"),
                "name": tags.get("name"),
                "levels": levels,
                "height": round(h, 1) if h else None,
                "height_source": "osm" if h else "estimated",
            },
        })

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")))
    known = sum(1 for f in features if f["properties"]["height"])
    print(f"\nwrote {len(features)} buildings → {OUT} ({known} with a mapped height)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
