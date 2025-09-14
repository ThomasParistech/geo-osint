#!/usr/bin/python3
"""OpenStreetMap Centers of Interest."""
from dataclasses import dataclass

import numpy as np
import overpy
from natsort import natsorted

from geo_osint.gpx_distance import get_pairwise_distance_m
from geo_osint.utils.logger import logger


@dataclass
class CenterOfInterest:
    """Name, coordinates and OSM Id."""
    name: str
    lat: float
    lon: float
    osm_id: int

    @property
    def gmaps_url(self) -> str:
        """Google Maps URL."""
        return f"https://www.google.com/maps/@{self.lat},{self.lon},20z/data=!3m1!1e3"

    @property
    def osm_url(self) -> str:
        """OpenStreetMap URL."""
        return f"https://www.openstreetmap.org/{'way' if self.osm_id > 0 else 'node'}/{self.osm_id}"

    @staticmethod
    def from_overpass_result(result: overpy.Result) -> list["CenterOfInterest"]:
        """Create a list of CenterOfInterest from an Overpass API result."""
        centers_of_interest: list[CenterOfInterest] = []
        for way in result.ways:
            if "name" in way.tags:
                name = way.tags["name"]
                coords = [(float(node.lat), float(node.lon)) for node in way.nodes]
                lat_center = sum(lat for lat, lon in coords) / len(coords)
                lon_center = sum(lon for lat, lon in coords) / len(coords)
                centers_of_interest.append(CenterOfInterest(name=name, lat=lat_center, lon=lon_center,
                                                            osm_id=int(way.id)))

        for node in result.nodes:
            if "name" in node.tags:
                name = node.tags["name"]
                centers_of_interest.append(CenterOfInterest(name=name, lat=float(node.lat), lon=float(node.lon),
                                                            osm_id=int(node.id)))

        return natsorted(centers_of_interest, key=lambda x: x.name)

    @staticmethod
    def remove_duplicates(centers_of_interest: list["CenterOfInterest"],
                          dist_max_m: int) -> list["CenterOfInterest"]:
        """Remove duplicates from a list of CenterOfInterest based on coordinates."""
        unique_centers_of_interest: list[CenterOfInterest] = []
        pairwise_distances_m = get_pairwise_distance_m(lonlat_1=np.array([[coi.lon, coi.lat]
                                                                          for coi in centers_of_interest]))
        duplicate_ids: set[int] = set()
        for k, coi in enumerate(centers_of_interest):
            keep = k not in duplicate_ids

            if keep:
                unique_centers_of_interest.append(coi)

            duplicates_k = np.argwhere(pairwise_distances_m[k] < dist_max_m).reshape(-1)
            duplicate_ids.update(duplicates_k.tolist())

        logger.info(f"Removed {len(centers_of_interest) - len(unique_centers_of_interest)} duplicates "
                    f"from {len(centers_of_interest)} centers of interest "
                    f"using a distance threshold of {dist_max_m} m.")

        return unique_centers_of_interest

    @staticmethod
    def print(centers_of_interest: list["CenterOfInterest"]) -> None:
        """Print a list of CenterOfInterest."""
        n_points = len(centers_of_interest)
        for k, coi in enumerate(centers_of_interest):
            logger.info("\n".join((f"{k:0{len(str(n_points))}d}/{n_points} {coi.name}",
                                   "\t * " + coi.gmaps_url,
                                   "\t * " + coi.osm_url)))
