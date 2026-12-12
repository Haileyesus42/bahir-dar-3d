#!/usr/bin/env python3
"""Turn cached OSM XML tiles into a buildings GeoJSON.

    python3 scripts/build_geojson.py

Reads data/raw/*.xml (written by fetch_osm.py), writes data/buildings.geojson.
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "buildings_osm.geojson"

FLOOR_M = 3.2
DEFAULT_M = 6.4
FLAT_TYPES = {"garage", "garages", "shed", "hut", "kiosk", "roof", "carport"}


def height_of(tags: dict[str, str]) -> tuple[float | None, str]:
    if tags.get("height"):
        try:
            return float(tags["height"].split()[0]), "osm"
        except ValueError:
            pass
    if tags.get("building:levels"):
        try:
            return float(tags["building:levels"]) * FLOOR_M, "osm"
        except ValueError:
            pass
    if tags.get("building") in FLAT_TYPES:
        return 3.0, "estimated"
    return DEFAULT_M, "estimated"


def main() -> int:
    nodes: dict[str, tuple[float, float]] = {}
    ways: list[ET.Element] = []
    files = sorted(RAW.glob("*.xml"))
    if not files:
        raise SystemExit("no tiles in data/raw — run scripts/fetch_osm.py first")

    for f in files:
        root = ET.fromstring(f.read_bytes())
        for node in root.findall("node"):
            nodes[node.get("id")] = (float(node.get("lon")), float(node.get("lat")))
        for way in root.findall("way"):
            tags = {t.get("k"): t.get("v") for t in way.findall("tag")}
            if "building" in tags:
                ways.append(way)

    features = []
    for way in ways:
        ring = []
        for nd in way.findall("nd"):
            pt = nodes.get(nd.get("ref"))
            if pt:
                ring.append(pt)
        if len(ring) < 4:
            continue
        if ring[0] != ring[-1]:
            ring.append(ring[0])
        tags = {t.get("k"): t.get("v") for t in way.findall("tag")}
        h, src = height_of(tags)
        features.append({
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": [ring]},
            "properties": {
                "osm_id": way.get("id"),
                "building": tags.get("building"),
                "name": tags.get("name"),
                "levels": tags.get("building:levels"),
                "height": round(h, 1),
                "height_source": src,
            },
        })

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")))
    mapped = sum(1 for f in features if f["properties"]["height_source"] == "osm")
    print(f"{len(features)} buildings ({mapped} with mapped height) → {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
