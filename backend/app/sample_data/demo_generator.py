"""Generates a clearly labelled Velachery demonstration dataset for testing without external feeds."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np


def create_demo_files(target_dir: Path) -> list[dict[str, Any]]:
    """Create synthetic demonstration files (UAV post-flood image, pre-event image, NavIC GNSS CSV, flood polygon)."""
    target_dir.mkdir(parents=True, exist_ok=True)
    created: list[dict[str, Any]] = []

    # 1. Pre-event synthetic aerial frame (clean dry street + rooftops)
    pre_img = np.full((540, 960, 3), (72, 78, 84), dtype=np.uint8)
    # Buildings
    cv2.rectangle(pre_img, (110, 90), (330, 260), (145, 155, 165), -1)
    cv2.rectangle(pre_img, (110, 90), (330, 260), (200, 210, 220), 3)
    cv2.rectangle(pre_img, (560, 120), (820, 320), (135, 145, 155), -1)
    cv2.rectangle(pre_img, (560, 120), (820, 320), (190, 200, 210), 3)
    pre_path = target_dir / "demo_velachery_pre_event.jpg"
    cv2.imwrite(str(pre_path), pre_img)
    created.append({
        "filename": pre_path.name,
        "file_category": "pre_event_image",
        "content_type": "image/jpeg",
        "size_bytes": pre_path.stat().st_size,
        "storage_path": str(pre_path),
    })

    # 2. Post-flood synthetic UAV frame (floodwater, damaged roof texture, rescue vest person, stranded vehicle)
    post_img = np.full((540, 960, 3), (110, 95, 68), dtype=np.uint8)  # muddy floodwater tone
    # Building 1 (intact roof surrounded by water)
    cv2.rectangle(post_img, (110, 90), (330, 260), (150, 158, 166), -1)
    cv2.rectangle(post_img, (110, 90), (330, 260), (210, 215, 220), 3)
    # Building 2 (visible debris/edge disruption on roof)
    cv2.rectangle(post_img, (560, 120), (820, 320), (120, 126, 132), -1)
    cv2.rectangle(post_img, (560, 120), (820, 320), (220, 220, 220), 3)
    for offset in range(580, 800, 18):
        cv2.line(post_img, (offset, 135), (offset + 12, 305), (45, 48, 52), 3)
        cv2.line(post_img, (575, 140 + (offset % 140)), (805, 160 + (offset % 120)), (230, 230, 230), 2)
    # Stranded vehicle silhouette
    cv2.rectangle(post_img, (380, 360), (470, 415), (195, 180, 160), -1)
    cv2.rectangle(post_img, (380, 360), (470, 415), (240, 240, 240), 2)
    # High-visibility person clusters (on rooftop & near flooded road)
    cv2.circle(post_img, (215, 175), 11, (20, 95, 250), -1)
    cv2.circle(post_img, (690, 220), 12, (20, 110, 255), -1)
    cv2.circle(post_img, (425, 340), 10, (15, 140, 255), -1)

    post_path = target_dir / "demo_velachery_uav_post_flood.jpg"
    cv2.imwrite(str(post_path), post_img)
    created.append({
        "filename": post_path.name,
        "file_category": "uav_image",
        "content_type": "image/jpeg",
        "size_bytes": post_path.stat().st_size,
        "storage_path": str(post_path),
    })

    # 3. Simulated NavIC-compatible GNSS telemetry CSV
    csv_path = target_dir / "demo_velachery_navic_telemetry.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "timestamp_sec", "timestamp", "latitude", "longitude", "altitude_m",
            "heading_deg", "pitch_deg", "roll_deg", "fov_deg", "hdop", "gnss_system", "navic_used"
        ])
        writer.writerow([0.0, "2026-12-01T09:15:00Z", 12.9768, 80.2228, 85.0, 42.0, -88.0, 0.5, 78.0, 1.4, "NavIC+GPS", "true"])
        writer.writerow([1.0, "2026-12-01T09:15:01Z", 12.9771, 80.2232, 85.0, 44.0, -88.0, 0.4, 78.0, 1.4, "NavIC+GPS", "true"])
    created.append({
        "filename": csv_path.name,
        "file_category": "gnss_telemetry",
        "content_type": "text/csv",
        "size_bytes": csv_path.stat().st_size,
        "storage_path": str(csv_path),
    })

    # 4. Simulated flood extent GeoJSON in Velachery (Baby Nagar / Dhandeeswaram / Lake area)
    flood_geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"name": "Simulated Velachery Flood Zone A (Baby Nagar)", "source": "demonstration"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[
                        [80.2210, 12.9732],
                        [80.2262, 12.9732],
                        [80.2262, 12.9782],
                        [80.2210, 12.9782],
                        [80.2210, 12.9732],
                    ]],
                },
            },
            {
                "type": "Feature",
                "properties": {"name": "Simulated Velachery Flood Zone B (Lake Bund)", "source": "demonstration"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[
                        [80.2140, 12.9738],
                        [80.2182, 12.9738],
                        [80.2182, 12.9770],
                        [80.2140, 12.9770],
                        [80.2140, 12.9738],
                    ]],
                },
            },
        ],
    }
    flood_path = target_dir / "demo_velachery_flood_extent.geojson"
    flood_path.write_text(json.dumps(flood_geojson, indent=2), encoding="utf-8")
    created.append({
        "filename": flood_path.name,
        "file_category": "flood_mask",
        "content_type": "application/geo+json",
        "size_bytes": flood_path.stat().st_size,
        "storage_path": str(flood_path),
    })

    return created
