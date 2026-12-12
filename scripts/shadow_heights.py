#!/usr/bin/env python3
"""Shadow-based building heights from a single overhead capture.

Method
------
For a building of height h casting a shadow of length L at sun elevation θ:

    h = L · tan(θ)

θ comes from the capture timestamp and the site coordinates (NOAA solar
position). L comes from the shadow mask: walk from the building footprint edge
along the sun's azimuth until the shadow ends.

This module implements the geometry and the measurement, and runs a synthetic
self-test so the maths can be verified without imagery. To use it on real data
you need a high-resolution capture (SkyFi / Pléiades / drone) with a known
timestamp, plus a shadow/object segmentation — that is the input this code
expects.

    python3 scripts/shadow_heights.py --selftest
"""

from __future__ import annotations

import argparse
import math
from datetime import datetime, timezone

# ---------------------------------------------------------------- solar geometry

def solar_position(lat: float, lon: float, when: datetime) -> tuple[float, float]:
    """Return (sun elevation, sun azimuth) in degrees for a UTC datetime."""
    day = when.timetuple().tm_yday
    hour = when.hour + when.minute / 60 + when.second / 3600

    # fractional year (radians)
    gamma = 2 * math.pi / 365 * (day - 1 + (hour - 12) / 24)
    eqtime = 229.18 * (0.000075 + 0.001868 * math.cos(gamma) - 0.032077 * math.sin(gamma)
                       - 0.014615 * math.cos(2 * gamma) - 0.040849 * math.sin(2 * gamma))
    decl = (0.006918 - 0.399912 * math.cos(gamma) + 0.070257 * math.sin(gamma)
            - 0.006758 * math.cos(2 * gamma) + 0.000907 * math.sin(2 * gamma)
            - 0.002697 * math.cos(3 * gamma) + 0.00148 * math.sin(3 * gamma))

    true_solar_time = (hour * 60 + eqtime + 4 * lon) % 1440
    hour_angle = math.radians(true_solar_time / 4 - 180)
    lat_r = math.radians(lat)

    cos_zenith = (math.sin(lat_r) * math.sin(decl)
                  + math.cos(lat_r) * math.cos(decl) * math.cos(hour_angle))
    cos_zenith = max(-1.0, min(1.0, cos_zenith))
    elevation = 90.0 - math.degrees(math.acos(cos_zenith))

    azimuth = math.degrees(math.atan2(
        math.sin(hour_angle),
        math.cos(hour_angle) * math.sin(lat_r) - math.tan(decl) * math.cos(lat_r),
    )) + 180.0

    return elevation, azimuth % 360.0


def height_from_shadow(shadow_len_m: float, sun_elevation_deg: float) -> float:
    if sun_elevation_deg <= 1.0:
        raise ValueError("sun too low — shadow length is unreliable")
    return shadow_len_m * math.tan(math.radians(sun_elevation_deg))


# ---------------------------------------------------------------- shadow sampling

def shadow_length(origin: tuple[float, float],
                  azimuth_deg: float,
                  is_shadow,
                  step_m: float = 0.25,
                  max_m: float = 120.0) -> float:
    """Walk from a footprint edge along the sun azimuth until the shadow ends.

    `is_shadow(x, y)` answers whether a point belongs to the shadow mask.
    Returns length in metres.
    """
    # shadow falls opposite the sun
    dx = -math.sin(math.radians(azimuth_deg))
    dy = -math.cos(math.radians(azimuth_deg))
    d = 0.0
    last = 0.0
    while d < max_m:
        d += step_m
        x = origin[0] + dx * d
        y = origin[1] + dy * d
        if is_shadow(x, y):
            last = d
        elif last > 0 and d - last > 3.0:  # allow small gaps (cars, trees)
            break
    return last


# ---------------------------------------------------------------- self-test

def _selftest() -> int:
    """Render a synthetic nadir scene with a known building and recover its height."""
    lat, lon = 11.5936, 37.3908
    when = datetime(2026, 12, 11, 9, 30, tzinfo=timezone.utc)
    elev, azim = solar_position(lat, lon, when)
    print(f"sun: elevation {elev:.1f}°  azimuth {azim:.1f}°")

    true_h = 18.0
    shadow_len = true_h / math.tan(math.radians(elev))
    print(f"true height {true_h} m → expected shadow {shadow_len:.1f} m")

    def is_shadow(x, y):
        # synthetic: shadow is a rectangle of that length along the sun azimuth
        ang = math.radians(azim)
        along = -x * math.sin(ang) - y * math.cos(ang)
        across = abs(-x * math.cos(ang) + y * math.sin(ang))
        return 0 < along <= shadow_len and across < 12

    measured = shadow_length((0.0, 0.0), azim, is_shadow)
    recovered = height_from_shadow(measured, elev)
    err = abs(recovered - true_h) / true_h * 100
    print(f"measured shadow {measured:.1f} m → height {recovered:.2f} m ({err:.1f}% error)")

    ok = err < 3.0
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--lat", type=float, default=11.5936)
    ap.add_argument("--lon", type=float, default=37.3908)
    ap.add_argument("--utc", type=str, help="capture time, ISO-8601, e.g. 2026-12-11T09:30:00Z")
    args = ap.parse_args()

    if args.selftest or not args.utc:
        raise SystemExit(_selftest())

    when = datetime.fromisoformat(args.utc.replace("Z", "+00:00"))
    elev, azim = solar_position(args.lat, args.lon, when)
    print(f"{when.isoformat()}  sun elevation {elev:.1f}°  azimuth {azim:.1f}°")
    print("Provide a shadow mask to measure; see README §Shadow heights.")
