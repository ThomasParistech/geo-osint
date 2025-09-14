#!/usr/bin/python3
"""Overpass API Query."""
import overpy


def query_inside_radius(query_elements: list[str],
                        center_lat: float,
                        center_lon: float,
                        radius_km: int) -> overpy.Result:
    """Query Overpass API for elements around a center point within a given radius.

    Example:
        # Retrieve all places of worship within 10 km of Biella city center
        result = query_inside_radius(
            query_elements=["way['amenity'='place_of_worship']"],
            center_lat=45.562,
            center_lon=8.057,
            radius_km=10,
        )

    How to build `query_elements`:
        1. Open OpenStreetMap and find an element of interest (e.g., a church):
           https://www.openstreetmap.org/way/428452003
        2. Right-click near the feature and select `Query features` to inspect its tags.
        3. Use the most relevant tags to build your query, for example:
           ["way['amenity'='place_of_worship']"] for churches

    Args:
        query_elements: List of Overpass query elements, e.g., ["node['amenity'='cafe']"])
        center_lat: Latitude of the center point
        center_lon: Longitude of the center point
        radius_km: Radius in kilometers
    """
    bounds_str = f"(around:{radius_km*1000},{center_lat:.5f},{center_lon:.5f})"
    body = "\n".join([f"{element}{bounds_str};" for element in query_elements])

    query = f"""[out:json][timeout:25];
        (
        {body}
        );
        (._;>;);
        out body;"""

    api = overpy.Overpass()
    return api.query(query)
