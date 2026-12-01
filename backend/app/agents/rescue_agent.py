"""Agent 5 — Rescue Decision Agent: Explainable priority scoring, isolation detection, and NetworkX routing."""

from __future__ import annotations

import json
import math
import uuid
from dataclasses import dataclass
from typing import Any

import networkx as nx
from pyproj import Transformer
from shapely.geometry import Point

from .accessibility_agent import RoadSegmentItem
from .damage_agent import DamageAssessmentItem
from .geolocation_agent import GeolocationItem
from .vision_agent import DetectionItem


@dataclass
class RescueRecommendationItem:
    id: str
    target_label: str
    detection_id: str | None
    latitude: float | None
    longitude: float | None
    is_potentially_isolated: bool
    priority_rank: int
    priority_score: float
    priority_level: str  # critical | high | medium | low
    confidence: float
    flood_exposure: float
    accessibility_score: float
    recommended_route: dict[str, Any] | None
    route_distance_m: float | None
    route_status: str
    explanation: str
    score_breakdown: dict[str, Any]


class RescueDecisionAgent:
    """Combines all agent outputs using deterministic, explainable rescue prioritization."""

    def __init__(self) -> None:
        self._to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32644", always_xy=True)

    def run(
        self,
        detections: list[DetectionItem],
        geolocations: list[GeolocationItem],
        road_segments: list[RoadSegmentItem],
        graph: nx.Graph,
        damage_assessments: list[DamageAssessmentItem],
        flood_union_wgs: Any | None = None,
    ) -> dict[str, Any]:
        logs: list[str] = []
        geo_by_det = {g.detection_id: g for g in geolocations}
        det_by_id = {d.id: d for d in detections}

        # Prioritize located people first, then high-severity damaged structures with coordinates
        candidates: list[dict[str, Any]] = []

        for d in detections:
            if d.label != "person":
                continue
            geo = geo_by_det.get(d.id)
            if geo and geo.latitude is not None and geo.longitude is not None:
                candidates.append(
                    {
                        "kind": "person",
                        "label": f"Person ({d.source_filename})",
                        "detection_id": d.id,
                        "lat": geo.latitude,
                        "lon": geo.longitude,
                        "det_conf": d.confidence,
                        "loc_conf": geo.location_confidence,
                    }
                )

        if not candidates:
            # Also include high/critical damage locations if no located people exist
            for dmg in damage_assessments:
                if dmg.latitude is not None and dmg.longitude is not None and dmg.severity in {"high", "critical"}:
                    candidates.append(
                        {
                            "kind": "structure",
                            "label": dmg.structure_name,
                            "detection_id": dmg.detection_id,
                            "lat": dmg.latitude,
                            "lon": dmg.longitude,
                            "det_conf": dmg.confidence,
                            "loc_conf": 0.75,
                        }
                    )

        if not candidates:
            logs.append("No geolocated people or critical structures available for rescue routing.")
            return {
                "recommendations": [],
                "logs": logs,
                "metrics": {"total_recommendations": 0, "isolated_count": 0, "high_priority_count": 0},
                "summary": "Skipped: no geolocated rescue targets available.",
                "status": "skipped",
            }

        # Identify safe staging nodes on the accessible road graph (outside flood extent)
        staging_nodes = self._find_staging_nodes(graph, flood_union_wgs)
        logs.append(f"Identified {len(staging_nodes)} accessible road staging node(s).")

        scored: list[RescueRecommendationItem] = []
        for c in candidates:
            pt = Point(c["lon"], c["lat"])
            in_flood = bool(flood_union_wgs is not None and flood_union_wgs.intersects(pt))
            near_flood = bool(flood_union_wgs is not None and flood_union_wgs.buffer(0.0004).intersects(pt))
            flood_exposure = 1.0 if in_flood else (0.65 if near_flood else 0.1)

            nearest_node, dist_to_road_m = self._nearest_graph_node(graph, c["lon"], c["lat"])
            route_geojson, route_dist_m, route_status = self._compute_route(
                graph, staging_nodes, nearest_node, c["lon"], c["lat"]
            )

            # Determine potential isolation
            is_isolated = bool(
                in_flood
                or route_status == "no_accessible_route"
                or (dist_to_road_m is not None and dist_to_road_m > 80.0)
            )

            # Accessibility score (0 = fully blocked, 1 = directly accessible)
            if route_status == "accessible_route_found" and dist_to_road_m is not None and dist_to_road_m <= 60.0:
                acc_score = 0.85
            elif route_status in {"accessible_route_found", "partial_route_to_nearest_road"}:
                acc_score = 0.45
            else:
                acc_score = 0.1

            # Nearby structural damage factor
            nearby_damage = self._nearby_damage_factor(c["lon"], c["lat"], damage_assessments)

            # Deterministic weighted priority score (0-100)
            isolation_pts = 35.0 if is_isolated else 8.0
            flood_pts = round(flood_exposure * 25.0, 1)
            access_pts = round((1.0 - acc_score) * 20.0, 1)
            damage_pts = round(nearby_damage * 10.0, 1)
            conf_pts = round(((c["det_conf"] + c["loc_conf"]) / 2.0) * 10.0, 1)

            total_score = round(min(100.0, isolation_pts + flood_pts + access_pts + damage_pts + conf_pts), 1)

            if total_score >= 75:
                level = "critical"
            elif total_score >= 55:
                level = "high"
            elif total_score >= 35:
                level = "medium"
            else:
                level = "low"

            reasons: list[str] = []
            if is_isolated:
                reasons.append("potentially isolated from accessible road network")
            if in_flood:
                reasons.append("inside mapped flood extent")
            elif near_flood:
                reasons.append("adjacent to flood boundary")
            if route_status == "accessible_route_found":
                reasons.append(f"estimated access route available ({route_dist_m:.0f}m)")
            else:
                reasons.append("no clear road route found — boat/air extraction may be needed")

            explanation = (
                f"Priority {level.upper()} ({total_score}/100): "
                + "; ".join(reasons).capitalize()
                + "."
            )

            scored.append(
                RescueRecommendationItem(
                    id=f"resc_{uuid.uuid4().hex[:12]}",
                    target_label=c["label"],
                    detection_id=c["detection_id"],
                    latitude=c["lat"],
                    longitude=c["lon"],
                    is_potentially_isolated=is_isolated,
                    priority_rank=0,
                    priority_score=total_score,
                    priority_level=level,
                    confidence=round((c["det_conf"] + c["loc_conf"]) / 2.0, 3),
                    flood_exposure=round(flood_exposure, 2),
                    accessibility_score=round(acc_score, 2),
                    recommended_route=route_geojson,
                    route_distance_m=round(route_dist_m, 1) if route_dist_m is not None else None,
                    route_status=route_status,
                    explanation=explanation,
                    score_breakdown={
                        "isolation_points": isolation_pts,
                        "flood_exposure_points": flood_pts,
                        "accessibility_penalty_points": access_pts,
                        "damage_proximity_points": damage_pts,
                        "confidence_points": conf_pts,
                    },
                )
            )

        scored.sort(key=lambda x: x.priority_score, reverse=True)
        for rank, item in enumerate(scored, start=1):
            item.priority_rank = rank

        isolated_count = sum(1 for s in scored if s.is_potentially_isolated)
        high_count = sum(1 for s in scored if s.priority_level in {"critical", "high"})

        logs.append(
            f"Ranked {len(scored)} rescue targets: {isolated_count} potentially isolated, "
            f"{high_count} critical/high priority."
        )

        return {
            "recommendations": scored,
            "logs": logs,
            "metrics": {
                "total_recommendations": len(scored),
                "isolated_count": isolated_count,
                "high_priority_count": high_count,
            },
            "summary": (
                f"Generated {len(scored)} prioritized rescue recommendation(s): "
                f"{isolated_count} potentially isolated, {high_count} high/critical priority."
            ),
            "status": "completed",
        }

    def _find_staging_nodes(self, graph: nx.Graph, flood_union_wgs: Any | None) -> list[tuple[float, float]]:
        if graph.number_of_nodes() == 0:
            return []
        safe = []
        for node in graph.nodes:
            if flood_union_wgs is None or not flood_union_wgs.buffer(0.0002).intersects(Point(node[0], node[1])):
                safe.append(node)
        return safe[:25] if safe else list(graph.nodes)[:10]

    def _nearest_graph_node(
        self, graph: nx.Graph, lon: float, lat: float
    ) -> tuple[tuple[float, float] | None, float | None]:
        if graph.number_of_nodes() == 0:
            return None, None
        tx, ty = self._to_utm.transform(lon, lat)
        best_node = None
        best_dist = float("inf")
        for node in graph.nodes:
            nx_utm, ny_utm = self._to_utm.transform(node[0], node[1])
            dist = math.hypot(tx - nx_utm, ty - ny_utm)
            if dist < best_dist:
                best_dist = dist
                best_node = node
        return best_node, best_dist

    def _compute_route(
        self,
        graph: nx.Graph,
        staging_nodes: list[tuple[float, float]],
        target_node: tuple[float, float] | None,
        target_lon: float,
        target_lat: float,
    ) -> tuple[dict[str, Any] | None, float | None, str]:
        if target_node is None or not staging_nodes:
            return None, None, "no_accessible_route"

        best_path = None
        best_len = float("inf")
        for start in staging_nodes:
            if start == target_node:
                best_path = [start]
                best_len = 0.0
                break
            try:
                path = nx.shortest_path(graph, source=start, target=target_node, weight="weight")
                length_m = sum(
                    graph[path[i]][path[i + 1]].get("length_m", 0.0)
                    for i in range(len(path) - 1)
                )
                if length_m < best_len:
                    best_len = length_m
                    best_path = path
            except nx.NetworkXNoPath:
                continue

        if best_path is None:
            return None, None, "no_accessible_route"

        coords: list[list[float]] = []
        if len(best_path) == 1:
            coords.append([best_path[0][0], best_path[0][1]])
        else:
            for i in range(len(best_path) - 1):
                edge_data = graph[best_path[i]][best_path[i + 1]]
                edge_coords = edge_data.get("coords") or [best_path[i], best_path[i + 1]]
                # Ensure direction matches path[i] -> path[i+1]
                first = (round(edge_coords[0][0], 5), round(edge_coords[0][1], 5))
                ordered = edge_coords if first == best_path[i] else list(reversed(edge_coords))
                for c in ordered:
                    pt = [round(c[0], 6), round(c[1], 6)]
                    if not coords or coords[-1] != pt:
                        coords.append(pt)

        # Append final connector from road node to target location
        coords.append([round(target_lon, 6), round(target_lat, 6)])

        geojson = {
            "type": "Feature",
            "properties": {"route_type": "estimated_rescue_access"},
            "geometry": {"type": "LineString", "coordinates": coords},
        }
        return geojson, best_len, "accessible_route_found"

    def _nearby_damage_factor(
        self, lon: float, lat: float, damage_assessments: list[DamageAssessmentItem]
    ) -> float:
        tx, ty = self._to_utm.transform(lon, lat)
        for dmg in damage_assessments:
            if dmg.latitude is None or dmg.longitude is None:
                continue
            dx, dy = self._to_utm.transform(dmg.longitude, dmg.latitude)
            if math.hypot(tx - dx, ty - dy) <= 120.0:
                if dmg.damage_class == "confirmed_damage":
                    return 1.0
                if dmg.damage_class == "suspected_structural_damage":
                    return 0.8
                if dmg.damage_class == "visible_damage":
                    return 0.5
        return 0.0
