#!/usr/bin/env python3
"""Green access: distance from every building to the nearest vegetated pixel.

    python3 scripts/green_access.py

Needs data/imagery/ndvi_mask.npy (written by scripts/ndvi.py) and
data/buildings.geojson. Produces:

    data/imagery/green_access.json   summary statistics
    data/imagery/green_access.csv    per-building distance (local only)
    data/imagery/green_access.png    heat map (local only)

The mask derives from the licensed SkyFi capture, so the per-building output is
kept out of the repository; only the summary numbers are published.
"""

from __future__ import annotations

import json
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
IMAGERY = ROOT / "data" / "imagery"
BBOX = (37.355, 11.555, 37.435, 11.635)
PIXEL_M = 10.2          # ~10 m at this latitude, close enough for a 100 m metric
BINS = (0, 50, 100, 200, 300, 500, 10000)


def build_index(mask: np.ndarray, cell: int = 8) -> dict:
    """Bucket vegetated pixels into cells so nearest-neighbour search is local."""
    idx: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for y, x in zip(*np.nonzero(mask)):
        idx.setdefault((y // cell, x // cell), []).append((y, x))
    return idx


def nearest_distance(index: dict, y: int, x: int, cell: int = 8, max_ring: int = 40) -> float:
    """Exact Euclidean distance (in pixels) by expanding rings of cells."""
    for ring in range(max_ring + 1):
        best = None
        cy, cx = y // cell, x // cell
        for gy in range(cy - ring, cy + ring + 1):
            for gx in range(cx - ring, cx + ring + 1):
                if max(abs(gy - cy), abs(gx - cx)) != ring:
                    continue
                for py, px in index.get((gy, gx), ()):
                    d = ((py - y) ** 2 + (px - x) ** 2) ** 0.5
                    if best is None or d < best:
                        best = d
        if best is not None:
            return best
    return float("inf")


def main() -> int:
    mask = np.load(IMAGERY / "ndvi_mask.npy")
    index = build_index(mask)
    h, w = mask.shape

    gj = json.loads((ROOT / "data" / "buildings.geojson").read_text())
    w0, s0, e0, n0 = BBOX

    rows = []
    for f in gj["features"]:
        ring = f["geometry"]["coordinates"][0]
        cx = sum(p[0] for p in ring) / len(ring)
        cy = sum(p[1] for p in ring) / len(ring)
        px = int((cx - w0) / (e0 - w0) * w)
        py = int((n0 - cy) / (n0 - s0) * h)
        if not (0 <= px < w and 0 <= py < h):
            continue
        d = nearest_distance(index, py, px)
        if not np.isfinite(d):
            continue
        rows.append((f["properties"].get("osm_id") or "", round(d * PIXEL_M, 1)))

    if not rows:
        raise SystemExit("no buildings fell inside the mask")

    values = np.array([r[1] for r in rows], dtype="float32")
    hist = {}
    for lo, hi in zip(BINS[:-1], BINS[1:]):
        label = f"{lo}-{hi}" if hi < 10000 else f"{lo}+"
        hist[label] = int(((values >= lo) & (values < hi)).sum())

    stats = {
        "buildings": len(rows),
        "median_m": round(float(np.median(values)), 1),
        "mean_m": round(float(values.mean()), 1),
        "p10_m": round(float(np.percentile(values, 10)), 1),
        "p90_m": round(float(np.percentile(values, 90)), 1),
        "within_100m_pct": round(float((values <= 100).mean() * 100), 1),
        "within_200m_pct": round(float((values <= 200).mean() * 100), 1),
        "histogram": hist,
        "method": "exact Euclidean distance from each footprint centroid to the nearest NDVI>0.3 pixel",
        "source": "SkyFi / Sentinel-2C, 2026-12-11T08:06Z",
    }
    (IMAGERY / "green_access.json").write_text(json.dumps(stats, indent=1))

    with (IMAGERY / "green_access.csv").open("w") as fh:
        fh.write("building_id,distance_m\n")
        for bid, d in rows:
            fh.write(f"{bid},{d}\n")

    # map: vegetation in green, each building as a dot coloured by its distance
    img = np.zeros((h, w, 3), dtype="uint8")
    img[~mask] = (16, 22, 28)
    img[mask] = (30, 96, 58)
    out = Image.fromarray(img).resize((900, int(900 * h / w)), Image.LANCZOS)
    draw = ImageDraw.Draw(out)
    scale = 900 / w
    for f, (_, d) in zip(gj["features"][:len(rows)], rows):
        ring = f["geometry"]["coordinates"][0]
        cx = sum(p[0] for p in ring) / len(ring)
        cy = sum(p[1] for p in ring) / len(ring)
        px = (cx - w0) / (e0 - w0) * 900
        py = (n0 - cy) / (n0 - s0) * out.height
        t = min(1.0, d / 200.0)
        colour = (int(245 - 40 * t), int(200 - 150 * t), int(120 - 90 * t))
        draw.ellipse([px - 1.2, py - 1.2, px + 1.2, py + 1.2], fill=colour)
    out.save(IMAGERY / "green_access.png")

    print(json.dumps(stats, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
