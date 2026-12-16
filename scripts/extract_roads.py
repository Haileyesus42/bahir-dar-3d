#!/usr/bin/env python3
"""Pull the main road network out of the cached OSM tiles for traffic + corridor logic."""
import json, xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "roads.json"
KEEP = {"motorway", "trunk", "primary", "secondary", "tertiary"}

nodes, ways = {}, []
for f in sorted(RAW.glob("*.xml")):
    root = ET.fromstring(f.read_bytes())
    for n in root.findall("node"):
        nodes[n.get("id")] = (float(n.get("lon")), float(n.get("lat")))
    for w in root.findall("way"):
        tags = {t.get("k"): t.get("v") for t in w.findall("tag")}
        if tags.get("highway") in KEEP:
            ways.append((tags, [nd.get("ref") for nd in w.findall("nd")]))

roads = []
for tags, refs in ways:
    pts = [nodes[r] for r in refs if r in nodes]
    if len(pts) < 2:
        continue
    roads.append({"name": tags.get("name"), "highway": tags["highway"], "pts": pts})

OUT.write_text(json.dumps({"roads": roads}, separators=(",", ":")))
print(len(roads), "roads ·", sum(len(r["pts"]) for r in roads), "points →", OUT.relative_to(ROOT))
