"""SQLite / SQLAlchemy database models and session management."""

from collections.abc import Generator
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Engine,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Session, relationship, sessionmaker

from .config import get_settings


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Mission(Base):
    __tablename__ = "missions"

    id = Column(String(64), primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    area_name = Column(String(200), default="Velachery, Chennai, Tamil Nadu, India")
    description = Column(Text, default="")
    data_source_type = Column(String(32), default="uploaded")  # uploaded | demonstration
    status = Column(String(32), default="created")  # created | processing | completed | failed
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    files = relationship("MissionFile", back_populates="mission", cascade="all, delete-orphan")
    agent_runs = relationship("AgentRun", back_populates="mission", cascade="all, delete-orphan")
    detections = relationship("VisionDetection", back_populates="mission", cascade="all, delete-orphan")
    geolocations = relationship("GeolocationResult", back_populates="mission", cascade="all, delete-orphan")
    road_segments = relationship("RoadSegmentResult", back_populates="mission", cascade="all, delete-orphan")
    damage_assessments = relationship("DamageAssessmentResult", back_populates="mission", cascade="all, delete-orphan")
    rescue_recommendations = relationship("RescueRecommendation", back_populates="mission", cascade="all, delete-orphan")


class MissionFile(Base):
    __tablename__ = "mission_files"

    id = Column(String(64), primary_key=True, index=True)
    mission_id = Column(String(64), ForeignKey("missions.id", ondelete="CASCADE"), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    file_category = Column(String(64), nullable=False)  # uav_video | uav_image | pre_event_image | satellite_image | gnss_telemetry | geojson_boundary | flood_mask | road_network
    content_type = Column(String(128), default="application/octet-stream")
    size_bytes = Column(Integer, default=0)
    storage_path = Column(Text, nullable=False)
    data_origin = Column(String(32), default="uploaded")  # uploaded | demonstration
    uploaded_at = Column(DateTime(timezone=True), default=utcnow)

    mission = relationship("Mission", back_populates="files")


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    mission_id = Column(String(64), ForeignKey("missions.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_name = Column(String(64), nullable=False)  # vision | geolocation | accessibility | damage | rescue
    status = Column(String(32), default="pending")  # pending | running | completed | failed | skipped
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    summary = Column(Text, default="")
    logs_json = Column(Text, default="[]")
    metrics_json = Column(Text, default="{}")
    error_message = Column(Text, nullable=True)

    mission = relationship("Mission", back_populates="agent_runs")


class VisionDetection(Base):
    __tablename__ = "vision_detections"

    id = Column(String(64), primary_key=True, index=True)
    mission_id = Column(String(64), ForeignKey("missions.id", ondelete="CASCADE"), nullable=False, index=True)
    source_file_id = Column(String(64), nullable=False)
    source_filename = Column(String(255), nullable=False)
    frame_index = Column(Integer, default=0)
    frame_timestamp_sec = Column(Float, default=0.0)
    label = Column(String(64), nullable=False)  # person | vehicle | building
    confidence = Column(Float, nullable=False)
    bbox_x1 = Column(Float, nullable=False)
    bbox_y1 = Column(Float, nullable=False)
    bbox_x2 = Column(Float, nullable=False)
    bbox_y2 = Column(Float, nullable=False)
    image_width = Column(Integer, default=0)
    image_height = Column(Integer, default=0)
    detector_engine = Column(String(64), default="opencv_fallback")
    annotated_media_path = Column(Text, nullable=True)

    mission = relationship("Mission", back_populates="detections")


class GeolocationResult(Base):
    __tablename__ = "geolocation_results"

    id = Column(String(64), primary_key=True, index=True)
    mission_id = Column(String(64), ForeignKey("missions.id", ondelete="CASCADE"), nullable=False, index=True)
    detection_id = Column(String(64), nullable=False, index=True)
    label = Column(String(64), nullable=False)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    altitude_m = Column(Float, nullable=True)
    utm_easting = Column(Float, nullable=True)
    utm_northing = Column(Float, nullable=True)
    utm_zone = Column(String(16), nullable=True)
    gnss_system = Column(String(32), default="unavailable")  # NavIC | GPS | GNSS | unavailable
    location_status = Column(String(32), default="unlocated")  # located | approximate | unlocated
    uncertainty_m = Column(Float, nullable=True)
    location_confidence = Column(Float, default=0.0)
    telemetry_timestamp = Column(String(64), nullable=True)
    heading_deg = Column(Float, nullable=True)
    pitch_deg = Column(Float, nullable=True)
    roll_deg = Column(Float, nullable=True)
    notes = Column(Text, default="")

    mission = relationship("Mission", back_populates="geolocations")


class RoadSegmentResult(Base):
    __tablename__ = "road_segment_results"

    id = Column(String(64), primary_key=True, index=True)
    mission_id = Column(String(64), ForeignKey("missions.id", ondelete="CASCADE"), nullable=False, index=True)
    osm_way_id = Column(String(64), nullable=True)
    road_name = Column(String(255), default="Unnamed Road")
    highway_type = Column(String(64), default="residential")
    accessibility_status = Column(String(32), nullable=False)  # accessible | potentially_blocked | flooded
    evidence_type = Column(String(32), default="estimated")  # estimated | verified
    flood_overlap_ratio = Column(Float, default=0.0)
    length_m = Column(Float, default=0.0)
    geometry_geojson = Column(Text, nullable=False)
    notes = Column(Text, default="")

    mission = relationship("Mission", back_populates="road_segments")


class DamageAssessmentResult(Base):
    __tablename__ = "damage_assessment_results"

    id = Column(String(64), primary_key=True, index=True)
    mission_id = Column(String(64), ForeignKey("missions.id", ondelete="CASCADE"), nullable=False, index=True)
    detection_id = Column(String(64), nullable=True)
    structure_name = Column(String(200), default="Detected Structure")
    category = Column(String(64), default="building")  # building | infrastructure | road_structure
    damage_class = Column(String(64), nullable=False)  # none | flood_exposure | visible_damage | suspected_structural_damage | confirmed_damage
    severity = Column(String(32), nullable=False)  # low | moderate | high | critical
    confidence = Column(Float, nullable=False)
    flood_exposed = Column(Boolean, default=False)
    affected_area_sqm = Column(Float, nullable=True)
    has_before_after = Column(Boolean, default=False)
    change_score = Column(Float, nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    evidence_summary = Column(Text, default="")
    annotated_image_path = Column(Text, nullable=True)

    mission = relationship("Mission", back_populates="damage_assessments")


class RescueRecommendation(Base):
    __tablename__ = "rescue_recommendations"

    id = Column(String(64), primary_key=True, index=True)
    mission_id = Column(String(64), ForeignKey("missions.id", ondelete="CASCADE"), nullable=False, index=True)
    target_label = Column(String(128), nullable=False)
    detection_id = Column(String(64), nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    is_potentially_isolated = Column(Boolean, default=False)
    priority_rank = Column(Integer, nullable=False)
    priority_score = Column(Float, nullable=False)
    priority_level = Column(String(32), nullable=False)  # critical | high | medium | low
    confidence = Column(Float, default=0.0)
    flood_exposure = Column(Float, default=0.0)
    accessibility_score = Column(Float, default=0.0)
    recommended_route_geojson = Column(Text, nullable=True)
    route_distance_m = Column(Float, nullable=True)
    route_status = Column(String(64), default="no_route_computed")
    explanation = Column(Text, nullable=False)
    score_breakdown_json = Column(Text, default="{}")

    mission = relationship("Mission", back_populates="rescue_recommendations")


def create_db_engine(database_url: str | None = None) -> Engine:
    settings = get_settings()
    url = database_url or settings.database_url
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args)


engine = create_db_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
