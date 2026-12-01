export type PageId = "rescue" | "damage" | "upload" | "reports";

export interface MissionFile {
  id: string;
  mission_id: string;
  filename: string;
  file_category:
    | "uav_video"
    | "uav_image"
    | "pre_event_image"
    | "satellite_image"
    | "gnss_telemetry"
    | "geojson_boundary"
    | "flood_mask"
    | "road_network";
  content_type: string;
  size_bytes: number;
  data_origin: string;
  uploaded_at: string;
}

export interface Mission {
  id: string;
  name: string;
  area_name: string;
  description: string;
  data_source_type: "uploaded" | "demonstration";
  status: "created" | "processing" | "completed" | "failed";
  error_message: string | null;
  created_at: string;
  updated_at: string;
  files: MissionFile[];
}

export interface AgentRun {
  id: number;
  mission_id: string;
  agent_name: "vision" | "geolocation" | "accessibility" | "damage" | "rescue";
  status: "pending" | "running" | "completed" | "failed" | "skipped";
  started_at: string | null;
  completed_at: string | null;
  summary: string;
  logs: string[];
  metrics: Record<string, unknown>;
  error_message: string | null;
}

export interface VisionDetection {
  id: string;
  mission_id: string;
  source_file_id: string;
  source_filename: string;
  frame_index: number;
  frame_timestamp_sec: number;
  label: "person" | "vehicle" | "building";
  confidence: number;
  bbox_x1: number;
  bbox_y1: number;
  bbox_x2: number;
  bbox_y2: number;
  image_width: number;
  image_height: number;
  detector_engine: string;
  annotated_media_url: string | null;
}

export interface GeolocationResult {
  id: string;
  mission_id: string;
  detection_id: string;
  label: string;
  latitude: number | null;
  longitude: number | null;
  altitude_m: number | null;
  utm_easting: number | null;
  utm_northing: number | null;
  utm_zone: string | null;
  gnss_system: string;
  location_status: "located" | "approximate" | "unlocated";
  uncertainty_m: number | null;
  location_confidence: number;
  telemetry_timestamp: string | null;
  heading_deg: number | null;
  pitch_deg: number | null;
  roll_deg: number | null;
  notes: string;
}

export interface RoadSegment {
  id: string;
  mission_id: string;
  osm_way_id: string | null;
  road_name: string;
  highway_type: string;
  accessibility_status: "accessible" | "potentially_blocked" | "flooded";
  evidence_type: "estimated" | "verified";
  flood_overlap_ratio: number;
  length_m: number;
  geometry: {
    type: "LineString";
    coordinates: [number, number][];
  };
  notes: string;
}

export interface DamageAssessment {
  id: string;
  mission_id: string;
  detection_id: string | null;
  structure_name: string;
  category: string;
  damage_class:
    | "none"
    | "flood_exposure"
    | "visible_damage"
    | "suspected_structural_damage"
    | "confirmed_damage";
  severity: "low" | "moderate" | "high" | "critical";
  confidence: number;
  flood_exposed: boolean;
  affected_area_sqm: number | null;
  has_before_after: boolean;
  change_score: number | null;
  latitude: number | null;
  longitude: number | null;
  evidence_summary: string;
  annotated_image_url: string | null;
}

export interface RescueRecommendation {
  id: string;
  mission_id: string;
  target_label: string;
  detection_id: string | null;
  latitude: number | null;
  longitude: number | null;
  is_potentially_isolated: boolean;
  priority_rank: number;
  priority_score: number;
  priority_level: "critical" | "high" | "medium" | "low";
  confidence: number;
  flood_exposure: number;
  accessibility_score: number;
  recommended_route: {
    type: "Feature";
    properties: Record<string, unknown>;
    geometry: {
      type: "LineString";
      coordinates: [number, number][];
    };
  } | null;
  route_distance_m: number | null;
  route_status: string;
  explanation: string;
  score_breakdown: Record<string, number>;
}

export interface MissionReport {
  mission: Mission;
  summary: {
    people_detected: number;
    vehicles_detected: number;
    buildings_detected: number;
    potentially_isolated_locations: number;
    blocked_road_segments: number;
    accessible_road_segments: number;
    high_priority_rescue_locations: number;
    damaged_or_exposed_structures: number;
  };
  agents: AgentRun[];
  detections: VisionDetection[];
  geolocations: GeolocationResult[];
  road_segments: RoadSegment[];
  damage_assessments: DamageAssessment[];
  rescue_recommendations: RescueRecommendation[];
  flood_zones_geojson: {
    type: "FeatureCollection";
    features: Record<string, unknown>[];
  } | null;
  annotated_media_urls: string[];
}
