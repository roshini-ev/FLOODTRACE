"""Agent 3 — Accessibility Agent: Flood extent analysis, OSM road network classification, and NetworkX graph."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    import geopandas as gpd
except ImportError:  # pragma: no cover
    gpd = None
import networkx as nx
import numpy as np
import shapely
from pyproj import Transformer
from shapely.geometry import LineString, MultiLineString, Polygon, mapping, shape
from shapely.ops import unary_union


@dataclass
class RoadSegmentItem:
    id: str
    osm_way_id: str | None
    road_name: str
    highway_type: str
    accessibility_status: str  # accessible | potentially_blocked | flooded
    evidence_type: str  # estimated | verified
    flood_overlap_ratio: float
    length_m: float
    geometry: dict[str, Any]
    notes: str


class AccessibilityAgent:
    """Identifies flooded/blocked/accessible roads and constructs a NetworkX routing graph."""

    def __init__(self) -> None:
        self._to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32644", always_xy=True)

    def _project_to_utm(self, geom: Any) -> Any:
        def _coords_to_utm(coords: np.ndarray) -> np.ndarray:
            easting, northing = self._to_utm.transform(coords[:, 0], coords[:, 1])
            return np.column_stack((easting, northing))

        return shapely.transform(geom, _coords_to_utm)

    def run(
        self,
        files: list[dict[str, Any]],
        fallback_road_geojson_path: Path | None = None,
    ) -> dict[str, Any]:
        logs: list[str] = []

        flood_files = [
            f for f in files if f["file_category"] in {"flood_mask", "geojson_boundary"}
        ]
        road_files = [f for f in files if f["file_category"] == "road_network"]

        flood_geoms_wgs: list[Any] = []
        for ff in flood_files:
            loaded = self._load_flood_polygons(Path(ff["storage_path"]))
            if loaded:
                flood_geoms_wgs.extend(loaded)
                logs.append(f"Loaded {len(loaded)} flood/boundary polygon(s) from {ff['filename']}.")

        road_features: list[dict[str, Any]] = []
        road_source = "none"
        if road_files:
            for rf in road_files:
                feats = self._load_road_features(Path(rf["storage_path"]))
                road_features.extend(feats)
                logs.append(f"Loaded {len(feats)} road segment(s) from uploaded {rf['filename']}.")
            road_source = "uploaded"
        elif fallback_road_geojson_path and fallback_road_geojson_path.exists():
            road_features = self._load_road_features(fallback_road_geojson_path)
            road_source = "velachery_osm_reference"
            logs.append(
                f"Loaded {len(road_features)} Velachery OpenStreetMap reference road segments."
            )

        if not road_features:
            logs.append("No road network data available for accessibility analysis.")
            return {
                "road_segments": [],
                "graph": nx.Graph(),
                "flood_union_wgs": None,
                "flood_geojson": None,
                "logs": logs,
                "metrics": {"total_roads": 0, "accessible": 0, "potentially_blocked": 0, "flooded": 0},
                "summary": "Skipped: no road network data available.",
                "status": "skipped",
            }

        flood_union_wgs = unary_union(flood_geoms_wgs) if flood_geoms_wgs else None
        flood_union_utm = (
            self._project_to_utm(flood_union_wgs)
            if flood_union_wgs is not None
            else None
        )
        flood_buffer_utm = flood_union_utm.buffer(12.0) if flood_union_utm is not None else None

        segments: list[RoadSegmentItem] = []
        graph = nx.Graph()

        for feat in road_features:
            geom_wgs = shape(feat["geometry"])
            if isinstance(geom_wgs, MultiLineString):
                lines = list(geom_wgs.geoms)
            elif isinstance(geom_wgs, LineString):
                lines = [geom_wgs]
            else:
                continue

            props = feat.get("properties") or {}
            road_name = str(props.get("name") or props.get("road_name") or "Unnamed Road")
            highway_type = str(props.get("highway") or props.get("highway_type") or "residential")
            osm_id = str(props.get("osm_id") or props.get("id") or "") or None
            verified_flag = str(props.get("verified_status") or "").strip().lower()

            for line in lines:
                if len(line.coords) < 2:
                    continue
                line_utm = self._project_to_utm(line)
                length_m = max(float(line_utm.length), 1.0)

                overlap_ratio = 0.0
                if verified_flag in {"accessible", "potentially_blocked", "flooded"}:
                    status = verified_flag
                    evidence_type = "verified"
                    notes = "Ground-verified road accessibility status from uploaded dataset."
                elif flood_union_utm is not None:
                    inter = line_utm.intersection(flood_union_utm)
                    overlap_ratio = min(1.0, float(inter.length) / length_m)
                    evidence_type = "estimated"
                    if overlap_ratio >= 0.25:
                        status = "flooded"
                        notes = f"Estimated flooded: {overlap_ratio*100:.0f}% intersects flood extent."
                    elif overlap_ratio >= 0.05 or line_utm.intersects(flood_buffer_utm):
                        status = "potentially_blocked"
                        notes = "Estimated potentially blocked: adjacent to or partially overlapping flood extent."
                    else:
                        status = "accessible"
                        notes = "Estimated accessible: no intersection with uploaded flood extent (unverified ground conditions)."
                else:
                    status = "accessible"
                    evidence_type = "estimated"
                    notes = "Estimated accessible (no flood extent mask provided; ground conditions unverified)."

                seg_id = f"road_{uuid.uuid4().hex[:12]}"
                segments.append(
                    RoadSegmentItem(
                        id=seg_id,
                        osm_way_id=osm_id,
                        road_name=road_name,
                        highway_type=highway_type,
                        accessibility_status=status,
                        evidence_type=evidence_type,
                        flood_overlap_ratio=round(overlap_ratio, 3),
                        length_m=round(length_m, 1),
                        geometry=mapping(line),
                        notes=notes,
                    )
                )

                # Add to NetworkX graph (exclude flooded roads from traversable rescue routes)
                if status != "flooded":
                    coords = list(line.coords)
                    start_node = (round(coords[0][0], 5), round(coords[0][1], 5))
                    end_node = (round(coords[-1][0], 5), round(coords[-1][1], 5))
                    penalty = 1.0 if status == "accessible" else 3.5
                    graph.add_edge(
                        start_node,
                        end_node,
                        weight=length_m * penalty,
                        length_m=length_m,
                        status=status,
                        road_name=road_name,
                        coords=coords,
                    )

        counts = {
            "total_roads": len(segments),
            "accessible": sum(1 for s in segments if s.accessibility_status == "accessible"),
            "potentially_blocked": sum(1 for s in segments if s.accessibility_status == "potentially_blocked"),
            "flooded": sum(1 for s in segments if s.accessibility_status == "flooded"),
            "road_source": road_source,
            "graph_nodes": graph.number_of_nodes(),
            "graph_edges": graph.number_of_edges(),
        }
        logs.append(
            f"Road analysis complete: {counts['accessible']} accessible, "
            f"{counts['potentially_blocked']} potentially blocked, {counts['flooded']} flooded."
        )

        flood_geojson = None
        if flood_union_wgs is not None:
            flood_geojson = {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {"layer": "flood_extent", "evidence": "uploaded"},
                        "geometry": mapping(flood_union_wgs),
                    }
                ],
            }

        return {
            "road_segments": segments,
            "graph": graph,
            "flood_union_wgs": flood_union_wgs,
            "flood_geojson": flood_geojson,
            "logs": logs,
            "metrics": counts,
            "summary": (
                f"Analysed {counts['total_roads']} road segments: "
                f"{counts['flooded']} flooded, {counts['potentially_blocked']} potentially blocked, "
                f"{counts['accessible']} accessible."
            ),
            "status": "completed",
        }

    def _load_flood_polygons(self, path: Path) -> list[Any]:
        if not path.exists() or path.suffix.lower() not in {".geojson", ".json"}:
            return []
        if gpd is not None:
            try:
                gdf = gpd.read_file(path)
                if not gdf.empty:
                    if gdf.crs and gdf.crs.to_epsg() != 4326:
                        gdf = gdf.to_crs("EPSG:4326")
                    polys = [
                        geom for geom in gdf.geometry
                        if geom is not None and not geom.is_empty and geom.geom_type in {"Polygon", "MultiPolygon"}
                    ]
                    if polys:
                        return polys
            except (OSError, ValueError, TypeError):
                pass
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            feats = raw.get("features", [raw] if raw.get("type") == "Feature" else [])
            polys = []
            for f in feats:
                g = shape(f["geometry"])
                if isinstance(g, Polygon) or g.geom_type == "MultiPolygon":
                    polys.append(g)
            return polys
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
            return []

    def _load_road_features(self, path: Path) -> list[dict[str, Any]]:
        if not path.exists():
            return []
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if raw.get("type") == "FeatureCollection":
                return raw.get("features", [])
            if raw.get("type") == "Feature":
                return [raw]
            return []
        except (OSError, json.JSONDecodeError, TypeError):
            return []
