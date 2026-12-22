#!/usr/bin/python3
"""Leaflet map of the French summits listed in google_earth/sommets_france.csv."""
import csv
import sys
from pathlib import Path

import folium
from branca.colormap import linear

from geo_osint.utils.logger import logger

REPO = Path(__file__).resolve().parents[1]


def label(row: dict) -> str:
    """Sub-massif, or the parent range when there is none (small ranges, sub-massif named after the summit)."""
    return row["massif"] or row["massif_parent"]


def main(
    csv_path: Path = REPO / "google_earth/sommets_france.csv", out: Path = REPO / "data/outputs/sommets_france.html",
) -> None:
    """Write an HTML map of the summits coloured by altitude, base and "difficile" sets as toggleable layers."""
    rows = list(csv.DictReader(csv_path.open(encoding="utf-8")))
    alts = [int(r["altitude"]) for r in rows]
    cmap = getattr(linear, "viridis").scale(min(alts), max(alts))  # noqa: B009  (set via setattr, invisible to mypy)
    cmap.caption = "Altitude (m)"

    m = folium.Map(location=(46.5, 2.5), zoom_start=6, tiles="OpenTopoMap")
    layers = {"0": folium.FeatureGroup("Base").add_to(m), "1": folium.FeatureGroup("Difficile (contour)").add_to(m)}
    for r, alt in zip(rows, alts):
        hard = r["difficile"] == "1"
        folium.CircleMarker(
            location=(float(r["latitude"]), float(r["longitude"])),
            radius=6, color=cmap(alt), weight=3 if hard else 1, fill=True, fill_opacity=0.15 if hard else 0.9,
            tooltip=f"{r['nom']} — {alt} m ({label(r)}){' — difficile' if hard else ''}",
        ).add_to(layers[r["difficile"]])
    folium.LayerControl(collapsed=False).add_to(m)
    cmap.add_to(m)
    out.parent.mkdir(parents=True, exist_ok=True)
    m.save(out)
    logger.info(out)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
