"""Central multi-agent mission processing pipeline."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from .agents.accessibility_agent import AccessibilityAgent
from .agents.damage_agent import DamageAssessmentAgent
from .agents.geolocation_agent import GeolocationAgent
from .agents.rescue_agent import RescueDecisionAgent
from .agents.vision_agent import VisionAgent
from .database import (
    AgentRun,
    DamageAssessmentResult,
    GeolocationResult,
    Mission,
    MissionFile,
    RescueRecommendation,
    RoadSegmentResult,
    VisionDetection,
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


SAMPLE_VELACHERY_ROADS = Path(__file__).resolve().parent / "sample_data" / "velachery_roads.geojson"


class MissionPipeline:
    """Orchestrates the 5 FLOODTRACE agents for a mission."""

    AGENT_NAMES = ["vision", "geolocation", "accessibility", "damage", "rescue"]

    def __init__(self) -> None:
        self.vision_agent = VisionAgent()
        self.geolocation_agent = GeolocationAgent()
        self.accessibility_agent = AccessibilityAgent()
        self.damage_agent = DamageAssessmentAgent()
        self.rescue_agent = RescueDecisionAgent()

    def process_mission(self, db: Session, mission_id: str) -> Mission:
        mission = db.query(Mission).filter(Mission.id == mission_id).first()
        if not mission:
            raise ValueError(f"Mission {mission_id} not found")

        mission.status = "processing"
        mission.error_message = None
        db.commit()

        # Clear previous run outputs for clean re-processing / retry
        self._clear_previous_results(db, mission_id)
        agent_runs = self._init_agent_runs(db, mission_id)

        files_orm = db.query(MissionFile).filter(MissionFile.mission_id == mission_id).all()
        files = [
            {
                "id": f.id,
                "filename": f.filename,
                "file_category": f.file_category,
                "storage_path": f.storage_path,
                "data_origin": f.data_origin,
            }
            for f in files_orm
        ]

        try:
            # 1. Vision Agent
            self._mark_running(db, agent_runs["vision"])
            vision_res = self.vision_agent.run(mission_id, files)
            self._save_agent_run(db, agent_runs["vision"], vision_res)
            detections = vision_res["detections"]
            self._persist_detections(db, mission_id, detections)

            # 2. Geolocation Agent
            self._mark_running(db, agent_runs["geolocation"])
            geo_res = self.geolocation_agent.run(detections, files)
            self._save_agent_run(db, agent_runs["geolocation"], geo_res)
            geolocations = geo_res["geolocations"]
            self._persist_geolocations(db, mission_id, geolocations)

            # 3 & 4. Accessibility Agent and Damage Assessment Agent in parallel
            self._mark_running(db, agent_runs["accessibility"])
            self._mark_running(db, agent_runs["damage"])

            with ThreadPoolExecutor(max_workers=2) as pool:
                acc_future = pool.submit(
                    self.accessibility_agent.run,
                    files,
                    SAMPLE_VELACHERY_ROADS if SAMPLE_VELACHERY_ROADS.exists() else None,
                )
                # Run accessibility first to obtain flood_union_wgs if flood mask exists,
                # while damage assessment can run concurrently once flood mask is parsed
                acc_res = acc_future.result()
                dmg_future = pool.submit(
                    self.damage_agent.run,
                    detections,
                    geolocations,
                    files,
                    acc_res.get("flood_union_wgs"),
                )
                dmg_res = dmg_future.result()

            self._save_agent_run(db, agent_runs["accessibility"], acc_res)
            self._save_agent_run(db, agent_runs["damage"], dmg_res)

            road_segments = acc_res["road_segments"]
            damage_assessments = dmg_res["damage_assessments"]
            self._persist_roads(db, mission_id, road_segments)
            self._persist_damage(db, mission_id, damage_assessments)

            # 5. Rescue Decision Agent
            self._mark_running(db, agent_runs["rescue"])
            rescue_res = self.rescue_agent.run(
                detections=detections,
                geolocations=geolocations,
                road_segments=road_segments,
                graph=acc_res["graph"],
                damage_assessments=damage_assessments,
                flood_union_wgs=acc_res.get("flood_union_wgs"),
            )
            self._save_agent_run(db, agent_runs["rescue"], rescue_res)
            self._persist_rescue(db, mission_id, rescue_res["recommendations"])

            mission.status = "completed"
            mission.updated_at = utcnow()
            db.commit()
            db.refresh(mission)
            return mission

        except Exception as exc:
            mission.status = "failed"
            mission.error_message = str(exc)
            mission.updated_at = utcnow()
            for run in agent_runs.values():
                if run.status == "running":
                    run.status = "failed"
                    run.error_message = str(exc)
                    run.completed_at = utcnow()
            db.commit()
            raise

    def _clear_previous_results(self, db: Session, mission_id: str) -> None:
        for model in (
            AgentRun,
            VisionDetection,
            GeolocationResult,
            RoadSegmentResult,
            DamageAssessmentResult,
            RescueRecommendation,
        ):
            db.query(model).filter(model.mission_id == mission_id).delete()
        db.commit()

    def _init_agent_runs(self, db: Session, mission_id: str) -> dict[str, AgentRun]:
        runs: dict[str, AgentRun] = {}
        for name in self.AGENT_NAMES:
            run = AgentRun(mission_id=mission_id, agent_name=name, status="pending")
            db.add(run)
            runs[name] = run
        db.commit()
        return runs

    def _mark_running(self, db: Session, run: AgentRun) -> None:
        run.status = "running"
        run.started_at = utcnow()
        db.commit()

    def _save_agent_run(self, db: Session, run: AgentRun, res: dict[str, Any]) -> None:
        run.status = res.get("status", "completed")
        run.completed_at = utcnow()
        run.summary = res.get("summary", "")
        run.logs_json = json.dumps(res.get("logs", []))
        run.metrics_json = json.dumps(res.get("metrics", {}))
        db.commit()

    def _persist_detections(self, db: Session, mission_id: str, items: list[Any]) -> None:
        for d in items:
            db.add(
                VisionDetection(
                    id=d.id,
                    mission_id=mission_id,
                    source_file_id=d.source_file_id,
                    source_filename=d.source_filename,
                    frame_index=d.frame_index,
                    frame_timestamp_sec=d.frame_timestamp_sec,
                    label=d.label,
                    confidence=d.confidence,
                    bbox_x1=d.bbox_x1,
                    bbox_y1=d.bbox_y1,
                    bbox_x2=d.bbox_x2,
                    bbox_y2=d.bbox_y2,
                    image_width=d.image_width,
                    image_height=d.image_height,
                    detector_engine=d.detector_engine,
                    annotated_media_path=d.annotated_media_path,
                )
            )
        db.commit()

    def _persist_geolocations(self, db: Session, mission_id: str, items: list[Any]) -> None:
        for g in items:
            db.add(
                GeolocationResult(
                    id=g.id,
                    mission_id=mission_id,
                    detection_id=g.detection_id,
                    label=g.label,
                    latitude=g.latitude,
                    longitude=g.longitude,
                    altitude_m=g.altitude_m,
                    utm_easting=g.utm_easting,
                    utm_northing=g.utm_northing,
                    utm_zone=g.utm_zone,
                    gnss_system=g.gnss_system,
                    location_status=g.location_status,
                    uncertainty_m=g.uncertainty_m,
                    location_confidence=g.location_confidence,
                    telemetry_timestamp=g.telemetry_timestamp,
                    heading_deg=g.heading_deg,
                    pitch_deg=g.pitch_deg,
                    roll_deg=g.roll_deg,
                    notes=g.notes,
                )
            )
        db.commit()

    def _persist_roads(self, db: Session, mission_id: str, items: list[Any]) -> None:
        for r in items:
            db.add(
                RoadSegmentResult(
                    id=r.id,
                    mission_id=mission_id,
                    osm_way_id=r.osm_way_id,
                    road_name=r.road_name,
                    highway_type=r.highway_type,
                    accessibility_status=r.accessibility_status,
                    evidence_type=r.evidence_type,
                    flood_overlap_ratio=r.flood_overlap_ratio,
                    length_m=r.length_m,
                    geometry_geojson=json.dumps(r.geometry),
                    notes=r.notes,
                )
            )
        db.commit()

    def _persist_damage(self, db: Session, mission_id: str, items: list[Any]) -> None:
        for a in items:
            db.add(
                DamageAssessmentResult(
                    id=a.id,
                    mission_id=mission_id,
                    detection_id=a.detection_id,
                    structure_name=a.structure_name,
                    category=a.category,
                    damage_class=a.damage_class,
                    severity=a.severity,
                    confidence=a.confidence,
                    flood_exposed=a.flood_exposed,
                    affected_area_sqm=a.affected_area_sqm,
                    has_before_after=a.has_before_after,
                    change_score=a.change_score,
                    latitude=a.latitude,
                    longitude=a.longitude,
                    evidence_summary=a.evidence_summary,
                    annotated_image_path=a.annotated_image_path,
                )
            )
        db.commit()

    def _persist_rescue(self, db: Session, mission_id: str, items: list[Any]) -> None:
        for r in items:
            db.add(
                RescueRecommendation(
                    id=r.id,
                    mission_id=mission_id,
                    target_label=r.target_label,
                    detection_id=r.detection_id,
                    latitude=r.latitude,
                    longitude=r.longitude,
                    is_potentially_isolated=r.is_potentially_isolated,
                    priority_rank=r.priority_rank,
                    priority_score=r.priority_score,
                    priority_level=r.priority_level,
                    confidence=r.confidence,
                    flood_exposure=r.flood_exposure,
                    accessibility_score=r.accessibility_score,
                    recommended_route_geojson=json.dumps(r.recommended_route) if r.recommended_route else None,
                    route_distance_m=r.route_distance_m,
                    route_status=r.route_status,
                    explanation=r.explanation,
                    score_breakdown_json=json.dumps(r.score_breakdown),
                )
            )
        db.commit()
