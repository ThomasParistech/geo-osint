#!/usr/bin/python3
"""Google Maps Satellite Screenshots."""
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import overpy
import pathvalidate
from playwright.sync_api import sync_playwright
from playwright.sync_api import TimeoutError

from geo_osint.centers_of_interest import CenterOfInterest
from geo_osint.query import query_inside_radius
from geo_osint.utils.logger import logger


def save_satellite_screenshots(result: overpy.Result, output_folder: str) -> None:
    """Save Google Maps satellite screenshots of centers of interest from an Overpass API result."""
    centers_of_interest = CenterOfInterest.from_overpass_result(result)
    centers_of_interest = CenterOfInterest.remove_duplicates(centers_of_interest, dist_max_m=200)

    datetime_str = datetime.now().astimezone(ZoneInfo("Europe/Paris")).strftime("%Y-%m-%d_%Hh%Mm%Ss")

    folder_results = os.path.join(output_folder, f"satellite_screenshots_{datetime_str}")
    os.makedirs(folder_results, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1200, "height": 1200})

        # Go to Google Maps once to accept cookies
        page.goto("https://www.google.com/maps", wait_until="domcontentloaded")
        time.sleep(2)
        try:
            # Wait up to 5 seconds for any consent button
            consent_button = page.locator(
                'button:has-text("I agree"), button:has-text("Tout accepter"), button:has-text("Accept all")'
            )
            consent_button.first.wait_for(timeout=5000)
            consent_button.first.click()
            time.sleep(1)
            logger.info("Consent button clicked.")
        except TimeoutError:
            logger.info("No consent button found, continuing...")

        # Take screenshots
        n_points = len(centers_of_interest)
        logger.info(f"Taking {n_points} screenshots into {folder_results}")
        for k, coi in enumerate(centers_of_interest):
            # "load" never fires reliably on Google Maps: it keeps streaming tiles
            page.goto(coi.gmaps_url, wait_until="domcontentloaded")
            time.sleep(2)  # wait for map tiles to load
            # Save screenshot
            safe_name = pathvalidate.sanitize_filename(coi.name).rstrip()
            image_name = f"{k:06d}_{safe_name}.png"
            page.screenshot(path=os.path.join(folder_results, image_name))

            logger.info(f"{k:0{len(str(n_points))}d}/{n_points} {image_name}\n"
                        f"\t * {coi.gmaps_url}\n"
                        f"\t * {coi.osm_url}")

        browser.close()


if __name__ == "__main__":
    result = query_inside_radius(query_elements=["way['amenity'='place_of_worship']"],
                                 center_lat=45.7098440,
                                 center_lon=6.5610220,
                                 radius_km=5)

    save_satellite_screenshots(result, output_folder="data/outputs")
