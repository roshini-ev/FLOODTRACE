"""Agent 4 — Damage Assessment Agent: Visible building damage, flood exposure, and before/after comparison."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from shapely.geometry import Point

from .geolocation_agent import GeolocationItem
from .vision_agent import DetectionItem


@dataclass
class DamageAssessmentItem:
    id: str
    detection_id: str | None
    structure_name: str
    category: str  # building | infrastructure | road_structure
    damage_class: str  # none | flood_exposure | visible_damage | suspected_structural_damage | confirmed_damage
    severity: str  # low | moderate | high | critical
    confidence: float
    flood_exposed: bool
    affected_area_sqm: float | None
    has_before_after: bool
    change_score: float | None
    latitude: float | None
    longitude: float | None
    evidence_summary: str
    annotated_image_path: str | None = None


class DamageAssessmentAgent:
    """Assesses building/infrastructure damage while distinguishing flood exposure from structural damage."""

    def run(
        self,
        detections: list[DetectionItem],
        geolocations: list[GeolocationItem],
        files: list[dict[str, Any]],
        flood_union_wgs: Any | None = None,
    ) -> dict[str, Any]:
        logs: list[str] = []
        geo_by_det = {g.detection_id: g for g in geolocations}

        pre_images = [f for f in files if f["file_category"] == "pre_event_image"]
        post_images = [
            f for f in files if f["file_category"] in {"uav_image", "satellite_image"}
        ]
        building_dets = [d for d in detections if d.label == "building"]

        before_after_score: float | None = None
        has_before_after = False
        if pre_images and post_images:
            before_after_score = self._compute_before_after_change(
                Path(pre_images[0]["storage_path"]),
                Path(post_images[0]["storage_path"]),
            )
            if before_after_score is not None:
                has_before_after = True
                logs.append(
                    f"Before/after comparison computed ({pre_images[0]['filename']} vs "
                    f"{post_images[0]['filename']}): change_score={before_after_score:.3f}"
                )

        if not building_dets and not has_before_after:
            logs.append("No building detections or pre/post image pairs available for damage assessment.")
            return {
                "damage_assessments": [],
                "logs": logs,
                "metrics": {"total_assessed": 0, "flood_exposure": 0, "visible_damage": 0, "suspected_structural_damage": 0, "confirmed_damage": 0},
                "summary": "Skipped: no building detections or before/after imagery available.",
                "status": "skipped",
            }

        assessments: list[DamageAssessmentItem] = []

        # Cache loaded source images for texture/debris inspection
        image_cache: dict[str, np.ndarray] = {}
        file_path_map = {f["id"]: Path(f["storage_path"]) for f in files}

        for idx, b in enumerate(building_dets, start=1):
            geo = geo_by_det.get(b.id)
            lat = geo.latitude if geo else None
            lon = geo.longitude if geo else None

            flood_exposed = False
            if flood_union_wgs is not None and lat is not None and lon is not None:
                pt = Point(lon, lat)
                flood_exposed = bool(flood_union_wgs.buffer(0.00015).intersects(pt))

            # Inspect local image crop for debris/edge disruption
            img = image_cache.get(b.source_file_id)
            if img is None and b.source_file_id in file_path_map:
                loaded = cv2.imread(str(file_path_map[b.source_file_id]))
                if loaded is not None:
                    image_cache[b.source_file_id] = loaded
                    img = loaded

            visual_disruption = self._measure_visual_disruption(img, b) if img is not None else 0.0
            area_px = max(1.0, (b.bbox_x2 - b.bbox_x1) * (b.bbox_y2 - b.bbox_y1))
            # Approximate footprint area if altitude is known, else None
            affected_area_sqm = None
            if geo and geo.altitude_m:
                gsd_m = max(0.03, geo.altitude_m * 0.0008)
                affected_area_sqm = round(area_px * (gsd_m ** 2), 1)

            # Strict classification rule: floodwater surrounding a building NEVER implies structural damage alone
            damage_class, severity, confidence, evidence = self._classify_structure(
                has_before_after=has_before_after,
                before_after_score=before_after_score,
                visual_disruption=visual_disruption,
                flood_exposed=flood_exposed,
                detection_confidence=b.confidence,
                location_confidence=geo.location_confidence if geo else 0.0,
            )

            assessments.append(
                DamageAssessmentItem(
                    id=f"dmg_{uuid.uuid4().hex[:12]}",
                    detection_id=b.id,
                    structure_name=f"Structure #{idx} ({b.source_filename})",
                    category="building",
                    damage_class=damage_class,
                    severity=severity,
                    confidence=confidence,
                    flood_exposed=flood_exposed,
                    affected_area_sqm=affected_area_sqm,
                    has_before_after=has_before_after,
                    change_score=round(before_after_score, 3) if before_after_score is not None else None,
                    latitude=lat,
                    longitude=lon,
                    evidence_summary=evidence,
                    annotated_image_path=b.annotated_media_path,
                )
            )

        counts = {
            "total_assessed": len(assessments),
            "flood_exposure": sum(1 for a in assessments if a.damage_class == "flood_exposure"),
            "visible_damage": sum(1 for a in assessments if a.damage_class == "visible_damage"),
            "suspected_structural_damage": sum(1 for a in assessments if a.damage_class == "suspected_structural_damage"),
            "confirmed_damage": sum(1 for a in assessments if a.damage_class == "confirmed_damage"),
        }
        logs.append(f"Damage assessment complete for {len(assessments)} structure(s).")

        return {
            "damage_assessments": assessments,
            "logs": logs,
            "metrics": counts,
            "summary": (
                f"Assessed {counts['total_assessed']} structures: "
                f"{counts['confirmed_damage']} confirmed, "
                f"{counts['suspected_structural_damage']} suspected structural, "
                f"{counts['visible_damage']} visible damage, "
                f"{counts['flood_exposure']} flood-exposed only."
            ),
            "status": "completed",
        }

    @staticmethod
    def _classify_structure(
        *,
        has_before_after: bool,
        before_after_score: float | None,
        visual_disruption: float,
        flood_exposed: bool,
        detection_confidence: float,
        location_confidence: float,
    ) -> tuple[str, str, float, str]:
        if has_before_after and before_after_score is not None and before_after_score >= 0.38 and visual_disruption >= 0.28:
            severity = "critical" if before_after_score >= 0.55 else "high"
            confidence = round(min(0.92, 0.55 + before_after_score * 0.5), 3)
            return (
                "confirmed_damage",
                severity,
                confidence,
                f"Before/after structural change ({before_after_score:.2f}) corroborated by "
                f"post-event visual disruption ({visual_disruption:.2f}).",
            )
        if visual_disruption >= 0.34:
            return (
                "suspected_structural_damage",
                "high",
                round(min(0.82, 0.45 + visual_disruption * 0.6), 3),
                f"High roof/wall edge irregularity and texture disruption ({visual_disruption:.2f}) "
                "observed in imagery; requires ground verification.",
            )
        if visual_disruption >= 0.22:
            return (
                "visible_damage",
                "moderate",
                round(min(0.78, 0.42 + visual_disruption * 0.55), 3),
                f"Moderate visible surface anomaly ({visual_disruption:.2f}) detected on structure.",
            )
        if flood_exposed:
            return (
                "flood_exposure",
                "moderate",
                round(min(0.85, 0.65 + (location_confidence * 0.2)), 3),
                "Structure is surrounded by or adjacent to mapped floodwater. "
                "Classified as flood exposure only (no structural damage evidence).",
            )
        return (
            "none",
            "low",
            round(detection_confidence, 3),
            "No visible damage or flood exposure detected.",
        )

    def _compute_before_after_change(self, pre_path: Path, post_path: Path) -> float | None:
        pre = cv2.imread(str(pre_path), cv2.IMREAD_GRAYSCALE)
        post = cv2.imread(str(post_path), cv2.IMREAD_GRAYSCALE)
        if pre is None or post is None:
            return None
        target_size = (512, 512)
        pre_r = cv2.GaussianBlur(cv2.resize(pre, target_size), (5, 5), 0)
        post_r = cv2.GaussianBlur(cv2.resize(post, target_size), (5, 5), 0)
        diff = cv2.absdiff(pre_r, post_r)
        changed_ratio = float(np.mean(diff > 35))
        mean_norm = float(np.mean(diff) / 255.0)
        return round(min(1.0, (changed_ratio * 0.65) + (mean_norm * 0.35)), 3)

    def _measure_visual_disruption(self, image: np.ndarray, det: DetectionItem) -> float:
        h, w = image.shape[:2]
        x1 = max(0, int(det.bbox_x1))
        y1 = max(0, int(det.bbox_y1))
        x2 = min(w, int(det.bbox_x2))
        y2 = min(h, int(det.bbox_y2))
        if x2 - x1 < 8 or y2 - y1 < 8:
            return 0.0
        crop = image[y1:y2, x1:x2]
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        edges = cv2.Canny(gray, 70, 170)
        edge_density = float(np.mean(edges > 0))
        score = min(1.0, (edge_density * 1.4) + min(0.35, lap_var / 4000.0))
        return round(score, 3)
