#!/usr/bin/env python3
"""Export the city model as a 3D Tiles tileset (glTF binary + tileset.json).

One tile is emitted for the whole city: at this size (≈11k buildings, ~150k
triangles) a single GLB loads instantly, and the point of this export is to
prove the delivery path into Cesium, not to demonstrate tiling. The README
describes how to split it into a quadtree when the model grows.

    python3 scripts/export_3dtiles.py

Output: data/tiles/tileset.json, data/tiles/city.glb
"""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GEOJSON = ROOT / "data" / "buildings.geojson"
TERRAIN = ROOT / "data" / "terrain.json"
OUT = ROOT / "data" / "tiles"

CENTER = (37.3908, 11.5936)
M_LAT = 110540.0
M_LON = 111320.0 * math.cos(math.radians(CENTER[1]))
FLOOR_M = 3.2
DEFAULT_M = 6.4


def terrain_sampler():
    if not TERRAIN.exists():
        return lambda lon, lat: 0.0
    t = json.loads(TERRAIN.read_text())
    w, s, e, n = t["bbox"]
    W, H, hs = t["width"], t["height"], t["heights"]

    def sample(lon, lat):
        fx = (lon - w) / (e - w) * (W - 1)
        fy = (n - lat) / (n - s) * (H - 1)
        if not (0 <= fx <= W - 1 and 0 <= fy <= H - 1):
            return t["min"]
        x0, y0 = int(fx), int(fy)
        x1, y1 = min(x0 + 1, W - 1), min(y0 + 1, H - 1)
        tx, ty = fx - x0, fy - y0
        g = lambda a, b: hs[b * W + a]
        return ((g(x0, y0) * (1 - tx) + g(x1, y0) * tx) * (1 - ty)
                + (g(x0, y1) * (1 - tx) + g(x1, y1) * tx) * ty)

    return sample


def local(lon, lat):
    return (lon - CENTER[0]) * M_LON, (lat - CENTER[1]) * M_LAT


def ecef(lon, lat, h):
    a, e2 = 6378137.0, 6.69437999014e-3
    la, lo = math.radians(lat), math.radians(lon)
    n = a / math.sqrt(1 - e2 * math.sin(la) ** 2)
    return ((n + h) * math.cos(la) * math.cos(lo),
            (n + h) * math.cos(la) * math.sin(lo),
            (n * (1 - e2) + h) * math.sin(la))


def enu_to_ecef_matrix(lon, lat, h):
    la, lo = math.radians(lat), math.radians(lon)
    sl, cl, so, co = math.sin(la), math.cos(la), math.sin(lo), math.cos(lo)
    east = (-so, co, 0.0)
    north = (-sl * co, -sl * so, cl)
    up = (cl * co, cl * so, sl)
    o = ecef(lon, lat, h)
    # column-major 4x4
    return [
        east[0], east[1], east[2], 0.0,
        north[0], north[1], north[2], 0.0,
        up[0], up[1], up[2], 0.0,
        o[0], o[1], o[2], 1.0,
    ]


def height_of(p):
    if p.get("height"):
        return max(2.5, float(p["height"]))
    if p.get("levels"):
        return max(2.5, float(p["levels"]) * FLOOR_M)
    if p.get("building") in {"garage", "garages", "shed", "hut", "kiosk", "roof", "carport"}:
        return 3.0
    return DEFAULT_M


def main() -> None:
    gj = json.loads(GEOJSON.read_text())
    sample = terrain_sampler()
    base_alt = 1800.0

    pts_all = [local(c[0], c[1]) for f in gj["features"] for c in f["geometry"]["coordinates"][0]]
    xs_all = [p[0] for p in pts_all]
    zs_all = [p[1] for p in pts_all]
    w, e = min(xs_all), max(xs_all)
    s_, n_ = min(zs_all), max(zs_all)
    SIZE = 16  # 4x4 grid

    cells: dict[tuple[int, int], list] = {}
    for f in gj["features"]:
        ring = f["geometry"]["coordinates"][0]
        lon, lat = ring[0]
        x, z = local(lon, lat)
        ix = min(SIZE - 1, max(0, int((x - w) / (e - w) * SIZE)))
        iz = min(SIZE - 1, max(0, int((z - s_) / (n_ - s_) * SIZE)))
        cells.setdefault((ix, iz), []).append(f)

    OUT.mkdir(parents=True, exist_ok=True)
    children = []
    total_tris = 0

    for (ix, iz), feats in sorted(cells.items()):
        pos, nrm, tri = build_geometry(feats, sample, base_alt)

        bin_pos = struct.pack(f"<{len(pos)}f", *pos)
        blob = bin_pos
        blob += b"\x00" * ((4 - len(blob) % 4) % 4)

        xs, ys, zs = pos[0::3], pos[1::3], pos[2::3]
        bmin = [min(xs), min(ys), min(zs)]
        bmax = [max(xs), max(ys), max(zs)]
        gltf = build_gltf(bin_pos, 0, len(pos) // 3, bmin, bmax, len(blob))
        glb = pack_glb(gltf, blob)

        name = f"tile_{ix}_{iz}.glb"
        (OUT / name).write_bytes(glb)
        total_tris += tri

        cx, cy, cz = [(bmin[i] + bmax[i]) / 2 for i in range(3)]
        hx, hy, hz = [(bmax[i] - bmin[i]) / 2 for i in range(3)]
        children.append({
            "boundingVolume": {"box": [cx, cy, cz, hx, 0, 0, 0, hy, 0, 0, 0, hz]},
            "geometricError": 0,
            "content": {"uri": name},
        })

    root_radius = max(abs(v) for v in [w, e, s_, n_]) + 500
    tileset = {
        "asset": {"version": "1.0", "generator": "bahir-dar-3d"},
        "geometricError": 512,
        "root": {
            "transform": enu_to_ecef_matrix(CENTER[0], CENTER[1], base_alt),
            "boundingVolume": {"box": [0, 150, 0, root_radius, 0, 0, 0, 400, 0, 0, 0, root_radius]},
            "geometricError": 512,
            "refine": "ADD",
            "children": children,
        },
    }
    (OUT / "tileset.json").write_text(json.dumps(tileset, indent=1))
    print(f"{len(children)} tiles, {total_tris:,} triangles → {OUT.relative_to(ROOT)}")


def simplify(pts, tol=1.2):
    """Drop points that sit within tol of the line between their neighbours."""
    if len(pts) < 5:
        return pts
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        ax, az = out[-1]
        bx, bz = pts[i]
        cx, cz = pts[i + 1]
        # perpendicular distance from b to the a→c segment
        dx, dz = cx - ax, cz - az
        L = math.hypot(dx, dz) or 1e-6
        d = abs((bx - ax) * dz - (bz - az) * dx) / L
        if d > tol:
            out.append((bx, bz))
    out.append(pts[-1])
    return out


def poly_area(pts):
    s = 0.0
    for i in range(len(pts) - 1):
        s += pts[i][0] * pts[i + 1][1] - pts[i + 1][0] * pts[i][1]
    return abs(s) / 2


def build_geometry(feats, sample, base_alt):
    pos, nrm, tri = [], [], 0
    for f in feats:
        ring = f["geometry"]["coordinates"][0]
        if len(ring) < 4:
            continue
        pts = simplify([local(lon, lat) for lon, lat in ring[:-1]])
        if len(pts) < 3 or poly_area(pts) < 25:      # skip sheds and detection noise
            continue
        cx = sum(p[0] for p in pts) / len(pts)
        cz = sum(p[1] for p in pts) / len(pts)
        ground = sample(CENTER[0] + cx / M_LON, CENTER[1] + cz / M_LAT) - base_alt
        h = height_of(f["properties"])

        for i in range(len(pts)):
            x1, z1 = pts[i]
            x2, z2 = pts[(i + 1) % len(pts)]
            dx, dz = x2 - x1, z2 - z1
            length = math.hypot(dx, dz)
            if length < 0.2:
                continue
            nx, nz = dz / length, -dx / length
            y0, y1 = ground, ground + h
            v = [(x1, y0, z1), (x2, y0, z2), (x2, y1, z2), (x1, y1, z1)]
            for a, b, c in ((0, 1, 2), (0, 2, 3)):
                for k in (a, b, c):
                    pos.extend(v[k])
                tri += 1

        for i in range(len(pts)):
            x1, z1 = pts[i]
            x2, z2 = pts[(i + 1) % len(pts)]
            for x, z in ((cx, cz), (x1, z1), (x2, z2)):
                pos.extend((x, ground + h, z))
            tri += 1

    return pos, nrm, tri


def build_gltf(bin_pos, nrm_bytes, nverts, bmin, bmax, bin_len):
    return {
        "asset": {"version": "2.0", "generator": "bahir-dar-3d"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{
            "attributes": {"POSITION": 0},
            "material": 0, "mode": 4,
        }]}],
        "extensionsUsed": ["KHR_materials_unlit"],
        "materials": [{
            "pbrMetallicRoughness": {"baseColorFactor": [0.55, 0.74, 0.82, 1.0]},
            "extensions": {"KHR_materials_unlit": {}},
            "doubleSided": True,
        }],
        "buffers": [{"byteLength": bin_len}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(bin_pos), "target": 34962},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": nverts, "type": "VEC3",
             "min": bmin, "max": bmax},

        ],
    }


def pack_glb(gltf, blob):
    jb = json.dumps(gltf, separators=(",", ":")).encode()
    jb += b" " * ((4 - len(jb) % 4) % 4)
    total = 12 + 8 + len(jb) + 8 + len(blob)
    out = struct.pack("<III", 0x46546C67, 2, total)
    out += struct.pack("<II", len(jb), 0x4E4F534A) + jb
    out += struct.pack("<II", len(blob), 0x004E4942) + blob
    return out


if __name__ == "__main__":
    main()
