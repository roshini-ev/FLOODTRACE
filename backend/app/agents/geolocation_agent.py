"""Agent 2 — Geolocation Agent: GNSS/NavIC telemetry ingestion, timestamp sync, and projection."""

from __future__ import annotations

import csv
import json
import math
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pyproj import Transformer

from .vision_agent import DetectionItem


@dataclass
class GeolocationItem:
    id: str
    detection_id: str
    label: str
    latitude: float | None
    longitude: float | None
    altitude_m: float | None
    utm_easting: float | None
    utm_northing: float | None
    utm_zone: str | None
    gnss_system: str  # NavIC | GPS | GNSS | unavailable
    location_status: str  # located | approximate | unlocated
    uncertainty_m: float | None
    location_confidence: float
    telemetry_timestamp: str | None
    heading_deg: float | None
    pitch_deg: float | None
    roll_deg: float | None
    notes: str


class GeolocationAgent:
    """Projects image/video detections to real-world coordinates using uploaded GNSS telemetry."""

    def __init__(self) -> None:
        # Velachery, Chennai lies in UTM Zone 44N (EPSG:32644)
        self._to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32644", always_xy=True)
        self._to_wgs = Transformer.from_crs("EPSG:32644", "EPSG:4326", always_xy=True)

    def run(
        self,
        detections: list[DetectionItem],
        files: list[dict[str, Any]],
    ) -> dict[str, Any]:
        logs: list[str] = []
        telemetry_files = [f for f in files if f["file_category"] == "gnss_telemetry"]

        if not detections:
            logs.append("No vision detections to geolocate.")
            return {
                "geolocations": [],
                "logs": logs,
                "metrics": {"located": 0, "approximate": 0, "unlocated": 0},
                "summary": "Skipped: no detections to geolocate.",
                "status": "skipped" if not telemetry_files else "completed",
            }

        telemetry_rows: list[dict[str, Any]] = []
        for tf in telemetry_files:
            rows = self._parse_telemetry(Path(tf["storage_path"]))
            telemetry_rows.extend(rows)
            logs.append(f"Loaded {len(rows)} GNSS telemetry records from {tf['filename']}.")

        results: list[GeolocationItem] = []

        if not telemetry_rows:
            logs.append("No valid GNSS telemetry available. Marking all detections as unlocated.")
            for d in detections:
                results.append(
                    GeolocationItem(
                        id=f"geo_{uuid.uuid4().hex[:12]}",
                        detection_id=d.id,
                        label=d.label,
                        latitude=None,
                        longitude=None,
                        altitude_m=None,
                        utm_easting=None,
                        utm_northing=None,
                        utm_zone=None,
                        gnss_system="unavailable",
                        location_status="unlocated",
                        uncertainty_m=None,
                        location_confidence=0.0,
                        telemetry_timestamp=None,
                        heading_deg=None,
                        pitch_deg=None,
                        roll_deg=None,
                        notes="No GNSS telemetry uploaded; coordinates not invented.",
                    )
                )
            return {
                "geolocations": results,
                "logs": logs,
                "metrics": {"located": 0, "approximate": 0, "unlocated": len(results)},
                "summary": f"Marked {len(results)} detection(s) as unlocated (no GNSS telemetry).",
                "status": "completed",
            }

        for idx, d in enumerate(detections):
            row = self._match_telemetry(d.frame_timestamp_sec, idx, telemetry_rows)
            geo = self._project_detection(d, row)
            results.append(geo)

        located_count = sum(1 for r in results if r.location_status == "located")
        approx_count = sum(1 for r in results if r.location_status == "approximate")
        unlocated_count = sum(1 for r in results if r.location_status == "unlocated")

        logs.append(
            f"Geolocation complete: {located_count} located, {approx_count} approximate, {unlocated_count} unlocated."
        )

        return {
            "geolocations": results,
            "logs": logs,
            "metrics": {
                "located": located_count,
                "approximate": approx_count,
                "unlocated": unlocated_count,
                "telemetry_records": len(telemetry_rows),
            },
            "summary": (
                f"Geolocated {located_count} detections precisely and {approx_count} approximately "
                f"({unlocated_count} unlocated)."
            ),
            "status": "completed",
        }

    def _parse_telemetry(self, path: Path) -> list[dict[str, Any]]:
        if not path.exists():
            return []
        suffix = path.suffix.lower()
        rows: list[dict[str, Any]] = []
        try:
            if suffix == ".csv":
                with path.open("r", encoding="utf-8-sig", newline="") as f:
                    for r in csv.DictReader(f):
                        normalized = self._normalize_row(r)
                        if normalized is not None:
                            rows.append(normalized)
            elif suffix == ".json":
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    data = data.get("telemetry", data.get("records", data.get("frames", [])))
                if isinstance(data, list):
                    for r in data:
                        if isinstance(r, dict):
                            normalized = self._normalize_row(r)
                            if normalized is not None:
                                rows.append(normalized)
        except (OSError, json.JSONDecodeError, csv.Error, ValueError):
            return []
        return rows

    def _normalize_row(self, raw: dict[str, Any]) -> dict[str, Any] | None:
        lower = {str(k).strip().lower(): v for k, v in raw.items()}
        lat = self._to_float(lower.get("latitude") or lower.get("lat"))
        lon = self._to_float(lower.get("longitude") or lower.get("lon") or lower.get("lng"))
        if lat is None or lon is None:
            return None
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
            return None

        ts_sec = self._to_float(lower.get("timestamp_sec") or lower.get("time_sec") or lower.get("t"))
        ts_str = str(lower.get("timestamp") or lower.get("utc_time") or (f"{ts_sec:.2f}s" if ts_sec is not None else ""))

        gnss_raw = str(lower.get("gnss_system") or lower.get("constellation") or "").strip()
        navic_flag = str(lower.get("navic_used") or lower.get("irnss") or "").strip().lower()
        if "navic" in gnss_raw.lower() or "irnss" in gnss_raw.lower() or navic_flag in {"true", "1", "yes"}:
            gnss_system = "NavIC"
        elif gnss_raw:
            gnss_system = gnss_raw
        else:
            gnss_system = "GNSS"

        return {
            "latitude": lat,
            "longitude": lon,
            "altitude_m": self._to_float(lower.get("altitude_m") or lower.get("alt") or lower.get("altitude")),
            "timestamp_sec": ts_sec,
            "timestamp_str": ts_str or None,
            "heading_deg": self._to_float(lower.get("heading_deg") or lower.get("heading") or lower.get("yaw")),
            "pitch_deg": self._to_float(lower.get("pitch_deg") or lower.get("pitch")),
            "roll_deg": self._to_float(lower.get("roll_deg") or lower.get("roll")),
            "fov_deg": self._to_float(lower.get("fov_deg") or lower.get("hfov")) or 78.0,
            "hdop": self._to_float(lower.get("hdop") or lower.get("accuracy_m")),
            "gnss_system": gnss_system,
        }

    @staticmethod
    def _to_float(val: Any) -> float | None:
        if val is None or val == "":
            return None
        try:
            f = float(val)
            return f if math.isfinite(f) else None
        except (TypeError, ValueError):
            return None

    def _match_telemetry(
        self, timestamp_sec: float, index: int, rows: list[dict[str, Any]]
    ) -> dict[str, Any]:
        with_ts = [r for r in rows if r["timestamp_sec"] is not None]
        if with_ts:
            return min(with_ts, key=lambda r: abs(r["timestamp_sec"] - timestamp_sec))
        return rows[index % len(rows)]

    def _project_detection(self, det: DetectionItem, row: dict[str, Any]) -> GeolocationItem:
        lat = row["latitude"]
        lon = row["longitude"]
        alt = row["altitude_m"]
        heading = row["heading_deg"]
        pitch = row["pitch_deg"]
        roll = row["roll_deg"]
        hdop = row["hdop"] or 3.5

        easting, northing = self._to_utm.transform(lon, lat)

        has_camera_pose = alt is not None and heading is not None and det.image_width > 0 and det.image_height > 0
        if has_camera_pose:
            # Project bounding box center onto ground plane relative to UAV nadir/oblique view
            cx = (det.bbox_x1 + det.bbox_x2) / 2.0
            cy = (det.bbox_y1 + det.bbox_y2) / 2.0
            nx = (cx / det.image_width) - 0.5
            ny = 0.5 - (cy / det.image_height)

            hfov_rad = math.radians(row["fov_deg"])
            vfov_rad = hfov_rad * (det.image_height / max(det.image_width, 1))
            pitch_rad = math.radians(pitch if pitch is not None else -90.0)
            # Effective ground footprint offset
            ground_scale = max(alt, 10.0) * math.tan(hfov_rad / 2.0) * 2.0
            forward_offset = ny * max(alt, 10.0) * math.tan(vfov_rad / 2.0) * 2.0
            if pitch_rad > -math.pi / 2.1:
                forward_offset += max(alt, 10.0) * 0.25 * math.cos(pitch_rad)
            right_offset = nx * ground_scale

            heading_rad = math.radians(heading)
            de = right_offset * math.cos(heading_rad) + forward_offset * math.sin(heading_rad)
            dn = -right_offset * math.sin(heading_rad) + forward_offset * math.cos(heading_rad)

            proj_e = easting + de
            proj_n = northing + dn
            proj_lon, proj_lat = self._to_wgs.transform(proj_e, proj_n)

            uncertainty = round(max(2.0, hdop * 1.8 + (0.04 * max(alt, 10.0))), 2)
            confidence = round(max(0.45, min(0.96, 1.0 - (uncertainty / 60.0))), 3)
            status = "located"
            notes = f"Projected via {row['gnss_system']} telemetry + camera heading ({heading:.1f} deg)."
        else:
            proj_e, proj_n = easting, northing
            proj_lon, proj_lat = lon, lat
            uncertainty = round(max(12.0, hdop * 4.5), 2)
            confidence = round(max(0.25, min(0.65, 0.7 - (uncertainty / 100.0))), 3)
            status = "approximate"
            notes = "Approximate UAV GNSS position; full camera attitude/altitude calibration unavailable."

        return GeolocationItem(
            id=f"geo_{uuid.uuid4().hex[:12]}",
            detection_id=det.id,
            label=det.label,
            latitude=round(proj_lat, 6),
            longitude=round(proj_lon, 6),
            altitude_m=alt,
            utm_easting=round(proj_e, 2),
            utm_northing=round(proj_n, 2),
            utm_zone="44N",
            gnss_system=row["gnss_system"],
            location_status=status,
            uncertainty_m=uncertainty,
            location_confidence=confidence,
            telemetry_timestamp=row["timestamp_str"],
            heading_deg=heading,
            pitch_deg=pitch,
            roll_deg=roll,
            notes=notes,
        )
