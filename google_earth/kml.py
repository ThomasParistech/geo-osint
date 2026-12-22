#!/usr/bin/env python3
"""Génère des KML <Camera> vers le Mont-Blanc dans data/candidates (nettoyé à chaque run)."""

import math
import shutil
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape

EARTH_RADIUS_M = 6_371_000.0
CANDIDATES_DIR = Path("data/candidates")


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = (
        math.sin(dp / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    )
    return 2.0 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def move_along_bearing(
    lat: float, lon: float, brng_deg: float, dist_m: float
) -> tuple[float, float]:
    p1 = math.radians(lat)
    l1 = math.radians(lon)
    br = math.radians(brng_deg)
    d = dist_m / EARTH_RADIUS_M

    p2 = math.asin(
        math.sin(p1) * math.cos(d) + math.cos(p1) * math.sin(d) * math.cos(br)
    )
    l2 = l1 + math.atan2(
        math.sin(br) * math.sin(d) * math.cos(p1),
        math.cos(d) - math.sin(p1) * math.sin(p2),
    )
    return math.degrees(p2), ((math.degrees(l2) + 180.0) % 360.0) - 180.0


def build_kml(
    name: str,
    lon: float,
    lat: float,
    alt: float,
    heading: float,
    tilt: float,
    roll: float,
    altitude_mode: str,
) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2">
  <Placemark>
    <name>{escape(name)}</name>
    <Camera>
      <longitude>{lon:.6f}</longitude>
      <latitude>{lat:.6f}</latitude>
      <altitude>{alt:.2f}</altitude>
      <heading>{heading:.2f}</heading>
      <tilt>{tilt:.2f}</tilt>
      <roll>{roll:.2f}</roll>
      <altitudeMode>{altitude_mode}</altitudeMode>
    </Camera>
  </Placemark>
</kml>
"""


def reset_dir(directory: Path) -> None:
    if directory.exists():
        shutil.rmtree(directory)
    directory.mkdir(parents=True, exist_ok=True)


def generate_camera_kml(
    point_a: tuple[float, float, float],
    point_b: tuple[float, float, float],
    *,
    name: str,
    forward_m: float = 0.0,
    alt_offset_m: float = 0.0,
    shift_b_right_deg: float = 0.0,
    shift_b_up_deg: float = 0.0,
    roll: float = 0.0,

) -> str:
    """Calcule la caméra KML de A vers B et écrit le fichier si output_path est fourni."""
    output_path = CANDIDATES_DIR / f"{name}.kml"

    lon_a, lat_a, alt_a = point_a
    lon_b, lat_b, alt_b = point_b

    az = bearing_deg(lat_a, lon_a, lat_b, lon_b)
    if forward_m != 0.0:
        # Total horizontal distance between A and B
        total_dist_m = distance_m(lat_a, lon_a, lat_b, lon_b)

        # Clamp movement to the A-B segment
        ratio = min(max(forward_m / total_dist_m, 0.0), 1.0)

        # Move horizontally along A-B
        cam_lat, cam_lon = move_along_bearing(
            lat_a, lon_a, az, forward_m
        )

        # Interpolate altitude along A-B as well
        cam_alt = alt_a + ratio * (alt_b - alt_a)
    else:
        cam_lat, cam_lon = lat_a, lon_a
        cam_alt = alt_a

    cam_alt += alt_offset_m

    horiz_dist = max(distance_m(cam_lat, cam_lon, lat_b, lon_b), 1e-3)
    elev_deg = math.degrees(math.atan2(alt_b - cam_alt, horiz_dist))
    tilt = 90.0 - elev_deg + shift_b_up_deg
    heading = (az - shift_b_right_deg) % 360.0

    kml = build_kml(
        name=name,
        lon=cam_lon,
        lat=cam_lat,
        alt=cam_alt,
        heading=heading,
        tilt=tilt,
        roll=roll,
        altitude_mode="absolute",
    )
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(kml, encoding="utf-8")

    return kml


# generate_camera_kml(
#     point_a=BREVENT,  # (lon, lat, alt)
#     point_b=(6.8652, 45.8326, 4806.0),  # (lon, lat, alt)
#     forward_m=250.0,
#     alt_offset_m=35.0,
#     shift_b_right_deg=3.0,
#     shift_b_up_deg=5.0,   # +4 à +8 pour remonter le massif et dégager le ciel
#     roll=0.0,
#     name="brevent_mb"
# )

# generate_camera_kml(
#     point_a=MONT_SAXE,
#     point_b=MONT_BLANC,
#     forward_m=200.0,
#     alt_offset_m=100.0,
#     shift_b_right_deg=0.0,
#     shift_b_up_deg=4.0,
#     roll=0.0,
#     name="vue_e_mont_de_la_saxe"
# )

# generate_camera_kml(
#     point_a=(6.7347, 45.8186, 2525.0),
#     point_b=MONT_BLANC,
#     forward_m=-800.0,
#     alt_offset_m=750.0,
#     shift_b_right_deg=0.0,
#     shift_b_up_deg=-3.0,
#     roll=0.0,
#     name="03_vue_so_mont_joly"
# )

#    generate_camera_kml(
#         point_a=BERTONE,
#         point_b=MONT_BLANC,
#         forward_m=-800.0,
#         alt_offset_m=750.0,
#         shift_b_right_deg=0.0,
#         shift_b_up_deg=0.0,
#         roll=0.0,
#         name="bertone"
#     )

# generate_camera_kml(
#     point_a=POINTE_LECHAUD,
#     point_b=MONT_BLANC,
#     forward_m=800.0,
#     alt_offset_m=0.0,
#     shift_b_right_deg=0.0,
#     shift_b_up_deg=-2.0,
#     roll=0.0,
#     name="léchaud"
# )

# generate_camera_kml(
#     point_a=AIGUILLE_FLORIA,
#     point_b=GRANDE_JORASSES,
#     forward_m=800.0,
#     alt_offset_m=0.0,
#     shift_b_right_deg=8.0,
#     shift_b_up_deg=-5.0,
#     roll=0.0,
#     name="jorasse_floria"
# )

# generate_camera_kml(
#     point_a=AIGUILLE_DU_MIDI,
#     point_b=AIGUILLE_VERTE,
#     forward_m=0.0,
#     alt_offset_m=0.0,
#     shift_b_right_deg=-5.0,
#     shift_b_up_deg=-15.0,
#     roll=0.0,
#     name="aiguille_verte_midi"
# )

#   generate_camera_kml(
#         point_a=AIGUILLE_BELVEDERE,
#         point_b=AIGUILLE_VERTE,
#         forward_m=600.0,
#         alt_offset_m=0.0,
#         shift_b_right_deg=-3.0,
#         shift_b_up_deg=-5.0,
#         roll=0.0,
#         name="aiguille_verte_belvedere"
#     )

#    generate_camera_kml(
#         point_a=BREVENT,
#         point_b=AIGUILLE_DU_MIDI,
#         forward_m=2500.0,
#         alt_offset_m=0.0,
#         shift_b_right_deg=0.0,
#         shift_b_up_deg=3.0,
#         roll=0.0,
#         name="aiguille_midi"
#     )


MONT_BLANC = (6.8652, 45.8326, 4806.0)
GRANDE_JORASSES = (6.9817, 45.8436, 4208.0)
AIGUILLE_FLORIA = (6.86866, 45.97589, 2888.0)
AIGUILLE_BELVEDERE = (6.8950, 45.9990, 2965.0)
POINTE_LECHAUD = (6.81700, 45.73299, 3128.0)
BERTONE = (6.97886, 45.80925, 1989.0)
MONT_SAXE = (6.9930, 45.8280, 2584.0)
AIGUILLE_VERTE = (6.9672, 45.9367, 4122.0)
AIGUILLE_DU_MIDI = (6.8875, 45.8792, 3842.0)
PETITE_AIGUILLE_VERTE = (6.9600, 45.9410, 3516.0)
BREVENT = (6.8375, 45.9333, 2525.0)
AIGUILLE_DU_PLAN = (6.90724, 45.89171, 3673.0)

if __name__ == "__main__":
    reset_dir(CANDIDATES_DIR)
    generate_camera_kml(
        point_a=AIGUILLE_DU_PLAN,
        point_b=AIGUILLE_DU_MIDI,
        forward_m=50.0,
        alt_offset_m=0.0,
        shift_b_right_deg=5.0,
        shift_b_up_deg=6.0,
        roll=0.0,
        name="aiguille_midi_plan"
    )
