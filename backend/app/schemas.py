"""Pydantic schemas for FLOODTRACE API."""

from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class MissionCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    area_name: str = Field(default="Velachery, Chennai, Tamil Nadu, India", max_length=200)
    description: str = Field(default="", max_length=2000)


class MissionFileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    mission_id: str
    filename: str
    file_category: str
    content_type: str
    size_bytes: int
    data_origin: str
    uploaded_at: datetime


class AgentRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    mission_id: str
    agent_name: str
    status: str
    started_at: datetime | None
    completed_at: datetime | None
    summary: str
    logs: list[str] = []
    metrics: dict[str, Any] = {}
    error_message: str | None = None


class MissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    area_name: str
    description: str
    data_source_type: str
    status: str
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime
    files: list[MissionFileOut] = []


class VisionDetectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    mission_id: str
    source_file_id: str
    source_filename: str
    frame_index: int
    frame_timestamp_sec: float
    label: str
    confidence: float
    bbox_x1: float
    bbox_y1: float
    bbox_x2: float
    bbox_y2: float
    image_width: int
    image_height: int
    detector_engine: str
    annotated_media_url: str | None = None


class GeolocationResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    mission_id: str
    detection_id: str
    label: str
    latitude: float | None
    longitude: float | None
    altitude_m: float | None
    utm_easting: float | None
    utm_northing: float | None
    utm_zone: str | None
    gnss_system: str
    location_status: str
    uncertainty_m: float | None
    location_confidence: float
    telemetry_timestamp: str | None
    heading_deg: float | None
    pitch_deg: float | None
    roll_deg: float | None
    notes: str


class RoadSegmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    mission_id: str
    osm_way_id: str | None
    road_name: str
    highway_type: str
    accessibility_status: str
    evidence_type: str
    flood_overlap_ratio: float
    length_m: float
    geometry: dict[str, Any]
    notes: str


class DamageAssessmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    mission_id: str
    detection_id: str | None
    structure_name: str
    category: str
    damage_class: str
    severity: str
    confidence: float
    flood_exposed: bool
    affected_area_sqm: float | None
    has_before_after: bool
    change_score: float | None
    latitude: float | None
    longitude: float | None
    evidence_summary: str
    annotated_image_url: str | None = None


class RescueRecommendationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    mission_id: str
    target_label: str
    detection_id: str | None
    latitude: float | None
    longitude: float | None
    is_potentially_isolated: bool
    priority_rank: int
    priority_score: float
    priority_level: str
    confidence: float
    flood_exposure: float
    accessibility_score: float
    recommended_route: dict[str, Any] | None = None
    route_distance_m: float | None
    route_status: str
    explanation: str
    score_breakdown: dict[str, Any] = {}


class MissionReportOut(BaseModel):
    mission: MissionOut
    summary: dict[str, Any]
    agents: list[AgentRunOut]
    detections: list[VisionDetectionOut]
    geolocations: list[GeolocationResultOut]
    road_segments: list[RoadSegmentOut]
    damage_assessments: list[DamageAssessmentOut]
    rescue_recommendations: list[RescueRecommendationOut]
    flood_zones_geojson: dict[str, Any] | None = None
    annotated_media_urls: list[str] = []
