"""Mission lifecycle, upload, processing, agent results, and report export endpoints."""

from __future__ import annotations

import csv
import io
import json
import re
import shutil
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import (
    AgentRun,
    DamageAssessmentResult,
    GeolocationResult,
    Mission,
    MissionFile,
    RescueRecommendation,
    RoadSegmentResult,
    VisionDetection,
    get_db,
)
from ..pipeline import MissionPipeline
from ..sample_data.demo_generator import create_demo_files
from ..schemas import (
    AgentRunOut,
    DamageAssessmentOut,
    GeolocationResultOut,
    MissionCreate,
    MissionFileOut,
    MissionOut,
    MissionReportOut,
    RescueRecommendationOut,
    RoadSegmentOut,
    VisionDetectionOut,
)

router = APIRouter(prefix="/api/missions", tags=["missions"])
pipeline = MissionPipeline()

ALLOWED_CATEGORIES = {
    "uav_video",
    "uav_image",
    "pre_event_image",
    "satellite_image",
    "gnss_telemetry",
    "geojson_boundary",
    "flood_mask",
    "road_network",
}

ALLOWED_EXTENSIONS = {
    ".mp4", ".avi", ".mov", ".mkv", ".webm",
    ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp",
    ".csv", ".json", ".geojson",
}


def _sanitize_filename(raw_name: str | None) -> str:
    base = Path(raw_name or "upload.bin").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).lstrip(".")
    return cleaned or "upload.bin"


def _parse_json_list(raw: str | None) -> list[Any]:
    if not raw:
        return []
    try:
        val = json.loads(raw)
        return val if isinstance(val, list) else []
    except json.JSONDecodeError:
        return []


def _parse_json_dict(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        val = json.loads(raw)
        return val if isinstance(val, dict) else {}
    except json.JSONDecodeError:
        return {}


def _to_output_url(storage_path: str | None) -> str | None:
    if not storage_path:
        return None
    settings = get_settings()
    try:
        rel = Path(storage_path).resolve().relative_to(Path(settings.output_dir).resolve())
        return "/outputs/" + str(rel).replace("\\", "/")
    except (ValueError, OSError):
        return None


def _get_mission_or_404(db: Session, mission_id: str) -> Mission:
    mission = db.query(Mission).filter(Mission.id == mission_id).first()
    if not mission:
        raise HTTPException(status_code=404, detail=f"Mission '{mission_id}' not found.")
    return mission


@router.post("", response_model=MissionOut, status_code=201)
def create_mission(payload: MissionCreate, db: Session = Depends(get_db)) -> Mission:
    mission = Mission(
        id=f"msn_{uuid.uuid4().hex[:10]}",
        name=payload.name.strip(),
        area_name=payload.area_name.strip(),
        description=payload.description.strip(),
        data_source_type="uploaded",
        status="created",
    )
    db.add(mission)
    db.commit()
    db.refresh(mission)
    return mission


@router.get("", response_model=list[MissionOut])
def list_missions(db: Session = Depends(get_db)) -> list[Mission]:
    return db.query(Mission).order_by(Mission.created_at.desc()).all()


@router.get("/{mission_id}", response_model=MissionOut)
def get_mission(mission_id: str, db: Session = Depends(get_db)) -> Mission:
    return _get_mission_or_404(db, mission_id)


@router.delete("/{mission_id}", status_code=204)
def delete_mission(mission_id: str, db: Session = Depends(get_db)) -> Response:
    mission = _get_mission_or_404(db, mission_id)
    settings = get_settings()
    db.delete(mission)
    db.commit()
    shutil.rmtree(Path(settings.upload_dir) / mission_id, ignore_errors=True)
    shutil.rmtree(Path(settings.output_dir) / mission_id, ignore_errors=True)
    return Response(status_code=204)


@router.post("/demo/create", response_model=MissionOut, status_code=201)
def create_and_process_demo_mission(db: Session = Depends(get_db)) -> Mission:
    """Creates and processes a clearly labelled demonstration dataset for Velachery, Chennai."""
    settings = get_settings()
    mission_id = f"msn_demo_{uuid.uuid4().hex[:8]}"
    mission = Mission(
        id=mission_id,
        name="Velachery Flood Demo (Simulated Dataset)",
        area_name="Velachery, Chennai, Tamil Nadu, India",
        description=(
            "Clearly labelled demonstration dataset with synthetic UAV pre/post imagery, "
            "simulated NavIC+GPS telemetry, and simulated flood extent over Velachery OSM roads."
        ),
        data_source_type="demonstration",
        status="created",
    )
    db.add(mission)
    db.commit()

    upload_dir = Path(settings.upload_dir) / mission_id
    demo_files = create_demo_files(upload_dir)
    for df in demo_files:
        db.add(
            MissionFile(
                id=f"fil_{uuid.uuid4().hex[:10]}",
                mission_id=mission_id,
                filename=df["filename"],
                file_category=df["file_category"],
                content_type=df["content_type"],
                size_bytes=df["size_bytes"],
                storage_path=df["storage_path"],
                data_origin="demonstration",
            )
        )
    db.commit()

    return pipeline.process_mission(db, mission_id)


@router.post("/{mission_id}/upload", response_model=MissionFileOut, status_code=201)
async def upload_mission_file(
    mission_id: str,
    file: UploadFile = File(...),
    file_category: str = Form(...),
    db: Session = Depends(get_db),
) -> MissionFile:
    _get_mission_or_404(db, mission_id)
    if file_category not in ALLOWED_CATEGORIES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file_category '{file_category}'. Allowed: {sorted(ALLOWED_CATEGORIES)}",
        )

    filename = _sanitize_filename(file.filename)
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file extension '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}",
        )

    settings = get_settings()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    content = await file.read()
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum allowed size of {settings.max_upload_mb} MB.",
        )

    file_id = f"fil_{uuid.uuid4().hex[:10]}"
    dest_dir = Path(settings.upload_dir) / mission_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / f"{file_id}_{filename}"
    dest_path.write_bytes(content)

    record = MissionFile(
        id=file_id,
        mission_id=mission_id,
        filename=filename,
        file_category=file_category,
        content_type=file.content_type or "application/octet-stream",
        size_bytes=len(content),
        storage_path=str(dest_path),
        data_origin="uploaded",
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.post("/{mission_id}/process", response_model=MissionOut)
def process_mission(mission_id: str, db: Session = Depends(get_db)) -> Mission:
    mission = _get_mission_or_404(db, mission_id)
    if not mission.files:
        raise HTTPException(
            status_code=400,
            detail="Cannot process mission with no uploaded files. Upload mission data first.",
        )
    return pipeline.process_mission(db, mission_id)


@router.post("/{mission_id}/retry", response_model=MissionOut)
def retry_mission(mission_id: str, db: Session = Depends(get_db)) -> Mission:
    return process_mission(mission_id, db)


@router.get("/{mission_id}/agents", response_model=list[AgentRunOut])
def get_agent_statuses(mission_id: str, db: Session = Depends(get_db)) -> list[AgentRunOut]:
    _get_mission_or_404(db, mission_id)
    runs = (
        db.query(AgentRun)
        .filter(AgentRun.mission_id == mission_id)
        .order_by(AgentRun.id.asc())
        .all()
    )
    return [
        AgentRunOut(
            id=r.id,
            mission_id=r.mission_id,
            agent_name=r.agent_name,
            status=r.status,
            started_at=r.started_at,
            completed_at=r.completed_at,
            summary=r.summary,
            logs=_parse_json_list(r.logs_json),
            metrics=_parse_json_dict(r.metrics_json),
            error_message=r.error_message,
        )
        for r in runs
    ]


@router.get("/{mission_id}/detections", response_model=list[VisionDetectionOut])
def get_detections(mission_id: str, db: Session = Depends(get_db)) -> list[VisionDetectionOut]:
    _get_mission_or_404(db, mission_id)
    rows = db.query(VisionDetection).filter(VisionDetection.mission_id == mission_id).all()
    return [
        VisionDetectionOut(
            id=d.id,
            mission_id=d.mission_id,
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
            annotated_media_url=_to_output_url(d.annotated_media_path),
        )
        for d in rows
    ]


@router.get("/{mission_id}/geolocation", response_model=list[GeolocationResultOut])
def get_geolocation(mission_id: str, db: Session = Depends(get_db)) -> list[GeolocationResult]:
    _get_mission_or_404(db, mission_id)
    return db.query(GeolocationResult).filter(GeolocationResult.mission_id == mission_id).all()


@router.get("/{mission_id}/accessibility", response_model=list[RoadSegmentOut])
def get_accessibility(mission_id: str, db: Session = Depends(get_db)) -> list[RoadSegmentOut]:
    _get_mission_or_404(db, mission_id)
    rows = db.query(RoadSegmentResult).filter(RoadSegmentResult.mission_id == mission_id).all()
    return [
        RoadSegmentOut(
            id=r.id,
            mission_id=r.mission_id,
            osm_way_id=r.osm_way_id,
            road_name=r.road_name,
            highway_type=r.highway_type,
            accessibility_status=r.accessibility_status,
            evidence_type=r.evidence_type,
            flood_overlap_ratio=r.flood_overlap_ratio,
            length_m=r.length_m,
            geometry=json.loads(r.geometry_geojson),
            notes=r.notes,
        )
        for r in rows
    ]


@router.get("/{mission_id}/damage", response_model=list[DamageAssessmentOut])
def get_damage_assessments(mission_id: str, db: Session = Depends(get_db)) -> list[DamageAssessmentOut]:
    _get_mission_or_404(db, mission_id)
    rows = db.query(DamageAssessmentResult).filter(DamageAssessmentResult.mission_id == mission_id).all()
    return [
        DamageAssessmentOut(
            id=a.id,
            mission_id=a.mission_id,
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
            annotated_image_url=_to_output_url(a.annotated_image_path),
        )
        for a in rows
    ]


@router.get("/{mission_id}/rescue", response_model=list[RescueRecommendationOut])
def get_rescue_recommendations(mission_id: str, db: Session = Depends(get_db)) -> list[RescueRecommendationOut]:
    _get_mission_or_404(db, mission_id)
    rows = (
        db.query(RescueRecommendation)
        .filter(RescueRecommendation.mission_id == mission_id)
        .order_by(RescueRecommendation.priority_rank.asc())
        .all()
    )
    return [
        RescueRecommendationOut(
            id=r.id,
            mission_id=r.mission_id,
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
            recommended_route=json.loads(r.recommended_route_geojson) if r.recommended_route_geojson else None,
            route_distance_m=r.route_distance_m,
            route_status=r.route_status,
            explanation=r.explanation,
            score_breakdown=_parse_json_dict(r.score_breakdown_json),
        )
        for r in rows
    ]


def _load_flood_zones_geojson(db: Session, mission_id: str) -> dict[str, Any] | None:
    flood_files = (
        db.query(MissionFile)
        .filter(
            MissionFile.mission_id == mission_id,
            MissionFile.file_category.in_(["flood_mask", "geojson_boundary"]),
        )
        .all()
    )
    features: list[dict[str, Any]] = []
    for ff in flood_files:
        p = Path(ff.storage_path)
        if p.exists() and p.suffix.lower() in {".geojson", ".json"}:
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
                if raw.get("type") == "FeatureCollection":
                    features.extend(raw.get("features", []))
                elif raw.get("type") == "Feature":
                    features.append(raw)
            except (OSError, json.JSONDecodeError, TypeError):
                continue
    if not features:
        return None
    return {"type": "FeatureCollection", "features": features}


@router.get("/{mission_id}/report", response_model=MissionReportOut)
def get_mission_report(mission_id: str, db: Session = Depends(get_db)) -> MissionReportOut:
    mission = _get_mission_or_404(db, mission_id)
    agents = get_agent_statuses(mission_id, db)
    detections = get_detections(mission_id, db)
    geolocations = get_geolocation(mission_id, db)
    roads = get_accessibility(mission_id, db)
    damage = get_damage_assessments(mission_id, db)
    rescue = get_rescue_recommendations(mission_id, db)
    flood_geojson = _load_flood_zones_geojson(db, mission_id)

    annotated_urls = sorted(
        {d.annotated_media_url for d in detections if d.annotated_media_url}
    )

    summary = {
        "people_detected": sum(1 for d in detections if d.label == "person"),
        "vehicles_detected": sum(1 for d in detections if d.label == "vehicle"),
        "buildings_detected": sum(1 for d in detections if d.label == "building"),
        "potentially_isolated_locations": sum(1 for r in rescue if r.is_potentially_isolated),
        "blocked_road_segments": sum(
            1 for r in roads if r.accessibility_status in {"flooded", "potentially_blocked"}
        ),
        "accessible_road_segments": sum(1 for r in roads if r.accessibility_status == "accessible"),
        "high_priority_rescue_locations": sum(
            1 for r in rescue if r.priority_level in {"critical", "high"}
        ),
        "damaged_or_exposed_structures": sum(1 for a in damage if a.damage_class != "none"),
    }

    return MissionReportOut(
        mission=MissionOut.model_validate(mission),
        summary=summary,
        agents=agents,
        detections=detections,
        geolocations=geolocations,
        road_segments=roads,
        damage_assessments=damage,
        rescue_recommendations=rescue,
        flood_zones_geojson=flood_geojson,
        annotated_media_urls=annotated_urls,
    )


@router.get("/{mission_id}/export/csv")
def export_mission_csv(mission_id: str, db: Session = Depends(get_db)) -> Response:
    report = get_mission_report(mission_id, db)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "record_type", "id", "label_or_name", "status_or_class", "priority_or_severity",
        "confidence", "latitude", "longitude", "details"
    ])
    for r in report.rescue_recommendations:
        writer.writerow([
            "rescue_recommendation", r.id, r.target_label, r.route_status,
            f"rank_{r.priority_rank}_{r.priority_level}_{r.priority_score}",
            r.confidence, r.latitude, r.longitude, r.explanation,
        ])
    for d in report.damage_assessments:
        writer.writerow([
            "damage_assessment", d.id, d.structure_name, d.damage_class, d.severity,
            d.confidence, d.latitude, d.longitude, d.evidence_summary,
        ])
    for rd in report.road_segments:
        writer.writerow([
            "road_segment", rd.id, rd.road_name, rd.accessibility_status, rd.evidence_type,
            1.0 - rd.flood_overlap_ratio, "", "", rd.notes,
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="floodtrace_{mission_id}.csv"'},
    )


@router.get("/{mission_id}/export/geojson")
def export_mission_geojson(mission_id: str, db: Session = Depends(get_db)) -> Response:
    report = get_mission_report(mission_id, db)
    features: list[dict[str, Any]] = []

    if report.flood_zones_geojson:
        for f in report.flood_zones_geojson.get("features", []):
            features.append(f)

    for rd in report.road_segments:
        features.append({
            "type": "Feature",
            "properties": {
                "feature_type": "road_segment",
                "id": rd.id,
                "road_name": rd.road_name,
                "accessibility_status": rd.accessibility_status,
                "evidence_type": rd.evidence_type,
                "length_m": rd.length_m,
            },
            "geometry": rd.geometry,
        })

    for r in report.rescue_recommendations:
        if r.latitude is not None and r.longitude is not None:
            features.append({
                "type": "Feature",
                "properties": {
                    "feature_type": "rescue_target",
                    "id": r.id,
                    "target_label": r.target_label,
                    "priority_rank": r.priority_rank,
                    "priority_score": r.priority_score,
                    "priority_level": r.priority_level,
                    "is_potentially_isolated": r.is_potentially_isolated,
                    "explanation": r.explanation,
                },
                "geometry": {"type": "Point", "coordinates": [r.longitude, r.latitude]},
            })
        if r.recommended_route:
            features.append(r.recommended_route)

    for d in report.damage_assessments:
        if d.latitude is not None and d.longitude is not None:
            features.append({
                "type": "Feature",
                "properties": {
                    "feature_type": "damage_assessment",
                    "id": d.id,
                    "structure_name": d.structure_name,
                    "damage_class": d.damage_class,
                    "severity": d.severity,
                    "confidence": d.confidence,
                },
                "geometry": {"type": "Point", "coordinates": [d.longitude, d.latitude]},
            })

    fc = {"type": "FeatureCollection", "features": features}
    return Response(
        content=json.dumps(fc, indent=2),
        media_type="application/geo+json",
        headers={"Content-Disposition": f'attachment; filename="floodtrace_{mission_id}.geojson"'},
    )
