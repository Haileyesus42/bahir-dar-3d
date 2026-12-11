# Bahir Dar in 3D

An open, reproducible 3D city model of Bahir Dar, Ethiopia — built from open building footprints, viewable in the browser.

This is the **LOD1** stage of a larger plan: every building extruded from its footprint to a mapped (or estimated) height, rendered as an interactive scene. It is the layer you can build legally and cheaply today; the roadmap below takes it to LOD2/LOD3 with satellite stereo and drone photogrammetry.

![Status](https://img.shields.io/badge/status-LOD1%20working-72f4cb) ![Data](https://img.shields.io/badge/data-OpenStreetMap%20ODbL-264653)

**[Live demo →](https://haileyesus42.github.io/bahir-dar-3d/)** · 3,864 buildings, 1.39 km² of footprints

![Bahir Dar LOD1 model](docs/preview.png)

---

## Why LOD1 first

City-scale 3D has three separable problems — footprints, heights, and appearance. Most failed projects try to solve all three at once on a budget.

- **Footprints are free and legal.** OpenStreetMap has them for Bahir Dar under ODbL.
- **Heights are the real work.** OSM carries `height`/`building:levels` for only a fraction of buildings; the rest need inference from imagery (shadows, stereo, monocular depth) or survey.
- **Appearance comes last.** Roof shape and façade texture only matter once the massing is right.

So: get the massing right first, in a format that loads fast, and treat height estimation as its own measured problem.

## What it does

```
OSM API (tiled, 50k-node limit)
        │  scripts/fetch_osm.py  → data/raw/*.xml
        ▼
   build_geojson.py  →  data/buildings.geojson
        │                 (footprint + height + height_source)
        ▼
   viewer/index.html  →  Three.js extruded model
                         colour-ramped by height, filterable
```

- Footprints are projected to local metres (equirectangular around the city centre) so the scene is metric, not "degrees".
- Heights come from `height`, then `building:levels` × 3.2 m, then a type-aware default (3 m for sheds/garages, 6.4 m for everything else). Every feature records which source was used.
- Geometry is merged into height buckets (one mesh per 2 m band) instead of one mesh per building — a few hundred draw calls collapse to a handful, which is what keeps 10k+ buildings interactive.

## Run it

```bash
python3 scripts/fetch_osm.py      # downloads tiles into data/raw (slow: OSM rate limits)
python3 scripts/build_geojson.py  # data/raw → data/buildings.geojson
python3 -m http.server 8000       # serve the folder
# open http://localhost:8000/viewer/
```

The viewer must be served over HTTP — opening the HTML from the filesystem will fail on `fetch()`.

### Controls

Drag to orbit, scroll to zoom, right-drag to pan. The slider hides every building below a height threshold — the quickest way to spot the city's vertical structure (and its errors). *Auto-rotate* for a hands-off view.

## Status and limits

| | |
|---|---|
| Level of detail | LOD1 — flat-roofed blocks, no roof shape, no textures |
| Terrain | Flat. No DEM, so hillside buildings sit at y = 0 |
| Heights | Mostly estimated; mapped heights are reported in the HUD |
| Coverage | The downloaded tile set, not the full city |
| Acquisition | OSM API allows 50k nodes per request, so fetching is tiled and slow |

These are deliberate. Each has a known fix in the roadmap.

## Roadmap

| Stage | What it adds | Source | Cost |
|---|---|---|---|
| **LOD1** ✅ | Footprints + heights | OSM + tag heuristics | free |
| **LOD1.5** | Real terrain | Copernicus DEM 30 m / SRTM | free |
| **LOD1.5** | Better heights | Shadow length from high-res imagery + solar geometry | low |
| **LOD2** | Roof shapes, setbacks | Satellite stereo DSM (Pléiades/SkyFi) or drone photogrammetry | medium |
| **LOD2.5** | Façade texture | Oblique drone captures | medium |
| **LOD3** | Windows, balconies, detail | Close-range photogrammetry / LiDAR | high |
| **Delivery** | Streaming to Cesium/Unreal | 3D Tiles export | medium |

The height-estimation step is the interesting research problem: for a building of footprint *A* casting a shadow of length *L* with sun elevation *θ*, the height is `h = L · tan θ`. With sun angle from the capture timestamp and shadow masks from segmentation, that gives metric heights without stereo — and it is exactly the kind of problem this stack is for.

## Data and licensing

- Building footprints: **© OpenStreetMap contributors**, [ODbL](https://www.openstreetmap.org/copyright). Attribution is rendered in the viewer and must stay if you reuse this.
- Height values derived from OSM tags inherit the same licence; estimated heights are this project's own inference and should be treated as approximate.
- A production deployment should pull from a Geofabrik extract or a self-hosted Overpass rather than tiling the public API.

## Repository layout

```
scripts/fetch_osm.py      tiled OSM download with caching and recursive subdivision
scripts/build_geojson.py  XML → GeoJSON with height resolution
viewer/index.html         Three.js scene, height filter, HUD, legend
data/raw/                 cached XML tiles (not committed)
data/buildings.geojson    generated model input
```

## Next steps

1. Replace estimated heights with shadow-based measurements over a high-resolution capture of the city centre, and publish the error distribution against the mapped subset.
2. Add the Copernicus DEM so the model sits on real terrain.
3. Export 3D Tiles and load it in Cesium to prove delivery at city scale.
4. Wire the massing to the solar-potential model from the Durban project — same footprints, same sun angles, different question.
