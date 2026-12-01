"""Comprehensive Pytest suite for FLOODTRACE backend, agents, pipeline, and API."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.agents.damage_agent import DamageAssessmentAgent
from app.agents.geolocation_agent import GeolocationAgent
from app.agents.vision_agent import DetectionItem
from app.database import init_db
from app.main import app


@pytest.fixture(scope="module")
def client() -> TestClient:
    init_db()
    with TestClient(app) as c:
        yield c


def test_health_check(client: TestClient) -> None:
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_create_list_delete_mission(client: TestClient) -> None:
    res = client.post(
        "/api/missions",
        json={"name": "Test Velachery Sector 1", "area_name": "Velachery, Chennai", "description": "Unit test"},
    )
    assert res.status_code == 201
    mission = res.json()
    assert mission["status"] == "created"
    mission_id = mission["id"]

    list_res = client.get("/api/missions")
    assert list_res.status_code == 200
    assert any(m["id"] == mission_id for m in list_res.json())

    del_res = client.delete(f"/api/missions/{mission_id}")
    assert del_res.status_code == 204


def test_upload_validation_and_workflow(client: TestClient, tmp_path: Path) -> None:
    m_res = client.post("/api/missions", json={"name": "Upload Validation Mission"})
    mission_id = m_res.json()["id"]

    # Invalid extension
    bad_ext = client.post(
        f"/api/missions/{mission_id}/upload",
        data={"file_category": "uav_image"},
        files={"file": ("malware.exe", b"1234", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    # Empty file
    empty_res = client.post(
        f"/api/missions/{mission_id}/upload",
        data={"file_category": "uav_image"},
        files={"file": ("empty.jpg", b"", "image/jpeg")},
    )
    assert empty_res.status_code == 400

    # Valid UAV image + GNSS telemetry + flood mask
    img = np.full((320, 480, 3), (90, 90, 90), dtype=np.uint8)
    cv2.rectangle(img, (60, 50), (220, 200), (180, 180, 180), -1)
    cv2.circle(img, (320, 140), 12, (20, 100, 250), -1)
    img_path = tmp_path / "uav_test.jpg"
    cv2.imwrite(str(img_path), img)

    up_img = client.post(
        f"/api/missions/{mission_id}/upload",
        data={"file_category": "uav_image"},
        files={"file": ("uav_test.jpg", img_path.read_bytes(), "image/jpeg")},
    )
    assert up_img.status_code == 201

    csv_bytes = (
        b"timestamp_sec,latitude,longitude,altitude_m,heading_deg,pitch_deg,gnss_system,navic_used\n"
        b"0.0,12.9765,80.2225,80,45,-88,NavIC+GPS,true\n"
    )
    up_csv = client.post(
        f"/api/missions/{mission_id}/upload",
        data={"file_category": "gnss_telemetry"},
        files={"file": ("telemetry.csv", csv_bytes, "text/csv")},
    )
    assert up_csv.status_code == 201

    proc = client.post(f"/api/missions/{mission_id}/process")
    assert proc.status_code == 200
    assert proc.json()["status"] == "completed"

    agents = client.get(f"/api/missions/{mission_id}/agents").json()
    assert len(agents) == 5
    assert all(a["status"] in {"completed", "skipped"} for a in agents)

    client.delete(f"/api/missions/{mission_id}")


def test_demo_mission_full_pipeline_and_exports(client: TestClient) -> None:
    res = client.post("/api/missions/demo/create")
    assert res.status_code == 201
    mission = res.json()
    assert mission["data_source_type"] == "demonstration"
    assert mission["status"] == "completed"
    mid = mission["id"]

    agents = client.get(f"/api/missions/{mid}/agents").json()
    assert [a["agent_name"] for a in agents] == ["vision", "geolocation", "accessibility", "damage", "rescue"]
    assert all(a["status"] == "completed" for a in agents)

    dets = client.get(f"/api/missions/{mid}/detections").json()
    assert len(dets) > 0
    assert any(d["label"] == "person" for d in dets)
    assert any(d["label"] == "building" for d in dets)

    geos = client.get(f"/api/missions/{mid}/geolocation").json()
    assert len(geos) == len(dets)
    assert any(g["gnss_system"] == "NavIC" and g["location_status"] == "located" for g in geos)

    roads = client.get(f"/api/missions/{mid}/accessibility").json()
    assert len(roads) >= 10
    statuses = {r["accessibility_status"] for r in roads}
    assert "flooded" in statuses
    assert "accessible" in statuses

    damage = client.get(f"/api/missions/{mid}/damage").json()
    assert len(damage) > 0

    rescue = client.get(f"/api/missions/{mid}/rescue").json()
    assert len(rescue) > 0
    assert rescue[0]["priority_rank"] == 1
    assert "Priority" in rescue[0]["explanation"]

    report = client.get(f"/api/missions/{mid}/report")
    assert report.status_code == 200
    assert report.json()["summary"]["people_detected"] >= 1

    csv_res = client.get(f"/api/missions/{mid}/export/csv")
    assert csv_res.status_code == 200
    assert "rescue_recommendation" in csv_res.text

    gj_res = client.get(f"/api/missions/{mid}/export/geojson")
    assert gj_res.status_code == 200
    gj = json.loads(gj_res.text)
    assert gj["type"] == "FeatureCollection"
    assert len(gj["features"]) > 0

    # Test retry endpoint
    retry_res = client.post(f"/api/missions/{mid}/retry")
    assert retry_res.status_code == 200
    assert retry_res.json()["status"] == "completed"

    client.delete(f"/api/missions/{mid}")


def test_geolocation_never_invents_coordinates() -> None:
    agent = GeolocationAgent()
    det = DetectionItem(
        id="det_1",
        source_file_id="f1",
        source_filename="img.jpg",
        frame_index=0,
        frame_timestamp_sec=0.0,
        label="person",
        confidence=0.8,
        bbox_x1=10,
        bbox_y1=10,
        bbox_x2=40,
        bbox_y2=50,
        image_width=640,
        image_height=480,
        detector_engine="opencv_hog_contour",
    )
    res = agent.run([det], files=[])
    assert res["metrics"]["unlocated"] == 1
    geo = res["geolocations"][0]
    assert geo.location_status == "unlocated"
    assert geo.latitude is None
    assert geo.longitude is None
    assert geo.gnss_system == "unavailable"


def test_damage_agent_distinguishes_flood_exposure_from_structural_damage(tmp_path: Path) -> None:
    from shapely.geometry import Polygon

    # Create a uniform clean rooftop image so visual disruption is very low
    img = np.full((300, 300, 3), (150, 150, 150), dtype=np.uint8)
    img_path = tmp_path / "clean_roof.jpg"
    cv2.imwrite(str(img_path), img)

    det = DetectionItem(
        id="det_b1",
        source_file_id="f_b1",
        source_filename="clean_roof.jpg",
        frame_index=0,
        frame_timestamp_sec=0.0,
        label="building",
        confidence=0.85,
        bbox_x1=50,
        bbox_y1=50,
        bbox_x2=200,
        bbox_y2=200,
        image_width=300,
        image_height=300,
        detector_engine="opencv_hog_contour",
    )
    geo = GeolocationAgent().run(
        [det],
        files=[],
    )["geolocations"][0]
    geo.latitude = 12.975
    geo.longitude = 80.223
    geo.location_confidence = 0.8

    flood_poly = Polygon([(80.220, 12.972), (80.226, 12.972), (80.226, 12.978), (80.220, 12.978)])
    dmg_res = DamageAssessmentAgent().run(
        detections=[det],
        geolocations=[geo],
        files=[{"id": "f_b1", "filename": "clean_roof.jpg", "file_category": "uav_image", "storage_path": str(img_path)}],
        flood_union_wgs=flood_poly,
    )
    item = dmg_res["damage_assessments"][0]
    assert item.flood_exposed is True
    assert item.damage_class == "flood_exposure"


def test_geolocation_handles_malformed_json_telemetry(tmp_path: Path) -> None:
    bad_json = tmp_path / "broken_telemetry.json"
    bad_json.write_text("{not-valid-json", encoding="utf-8")

    det = DetectionItem(
        id="det_bad",
        source_file_id="f1",
        source_filename="img.jpg",
        frame_index=0,
        frame_timestamp_sec=0.0,
        label="person",
        confidence=0.75,
        bbox_x1=10,
        bbox_y1=10,
        bbox_x2=40,
        bbox_y2=50,
        image_width=640,
        image_height=480,
        detector_engine="opencv_hog_contour",
    )
    res = GeolocationAgent().run(
        [det],
        files=[{"id": "t1", "filename": "broken_telemetry.json", "file_category": "gnss_telemetry", "storage_path": str(bad_json)}],
    )
    assert res["metrics"]["unlocated"] == 1
    assert res["geolocations"][0].location_status == "unlocated"


def test_upload_sanitizes_filename_and_delete_cleans_disk(client: TestClient) -> None:
    from app.config import get_settings

    m_res = client.post("/api/missions", json={"name": "Sanitization Test"})
    mid = m_res.json()["id"]

    up = client.post(
        f"/api/missions/{mid}/upload",
        data={"file_category": "gnss_telemetry"},
        files={"file": ("../../etc/evil telemetry?.csv", b"latitude,longitude\n12.97,80.22\n", "text/csv")},
    )
    assert up.status_code == 201
    assert "/" not in up.json()["filename"]
    assert ".." not in up.json()["filename"]

    upload_dir = Path(get_settings().upload_dir) / mid
    assert upload_dir.exists()

    del_res = client.delete(f"/api/missions/{mid}")
    assert del_res.status_code == 204
    assert not upload_dir.exists()


def test_accessibility_agent_verified_vs_estimated_and_graph(tmp_path: Path) -> None:
    from app.agents.accessibility_agent import AccessibilityAgent

    roads = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"id": "r1", "name": "Verified Dry Rd", "verified_status": "accessible"},
                "geometry": {"type": "LineString", "coordinates": [[80.215, 12.975], [80.218, 12.975]]},
            },
            {
                "type": "Feature",
                "properties": {"id": "r2", "name": "Flooded Ave"},
                "geometry": {"type": "LineString", "coordinates": [[80.220, 12.975], [80.224, 12.975]]},
            },
        ],
    }
    flood = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[80.219, 12.973], [80.225, 12.973], [80.225, 12.977], [80.219, 12.977], [80.219, 12.973]]],
                },
            }
        ],
    }
    road_path = tmp_path / "roads.geojson"
    flood_path = tmp_path / "flood.geojson"
    road_path.write_text(json.dumps(roads), encoding="utf-8")
    flood_path.write_text(json.dumps(flood), encoding="utf-8")

    res = AccessibilityAgent().run([
        {"file_category": "road_network", "filename": "roads.geojson", "storage_path": str(road_path)},
        {"file_category": "flood_mask", "filename": "flood.geojson", "storage_path": str(flood_path)},
    ])
    by_name = {s.road_name: s for s in res["road_segments"]}
    assert by_name["Verified Dry Rd"].evidence_type == "verified"
    assert by_name["Verified Dry Rd"].accessibility_status == "accessible"
    assert by_name["Flooded Ave"].evidence_type == "estimated"
    assert by_name["Flooded Ave"].accessibility_status == "flooded"
    # Flooded road must be excluded from the traversable NetworkX graph
    assert res["graph"].number_of_edges() == 1


def test_rescue_agent_isolation_and_priority_ordering() -> None:
    import networkx as nx
    from shapely.geometry import Polygon
    from app.agents.geolocation_agent import GeolocationItem
    from app.agents.rescue_agent import RescueDecisionAgent

    det_dry = DetectionItem("d1", "f1", "dry.jpg", 0, 0.0, "person", 0.85, 0, 0, 20, 40, 640, 480, "opencv")
    det_iso = DetectionItem("d2", "f1", "flood.jpg", 0, 1.0, "person", 0.85, 0, 0, 20, 40, 640, 480, "opencv")

    geo_dry = GeolocationItem("g1", "d1", "person", 12.9800, 80.2150, 60.0, None, None, "44N", "NavIC", "located", 5.0, 0.9, "0s", 0.0, -90.0, 0.0, "")
    geo_iso = GeolocationItem("g2", "d2", "person", 12.9740, 80.2280, 60.0, None, None, "44N", "NavIC", "located", 5.0, 0.9, "1s", 0.0, -90.0, 0.0, "")

    graph = nx.Graph()
    graph.add_edge((80.2150, 12.9800), (80.2160, 12.9800), weight=100.0, length_m=100.0, status="accessible", road_name="Safe Rd", coords=[(80.2150, 12.9800), (80.2160, 12.9800)])
    flood_poly = Polygon([(80.226, 12.972), (80.230, 12.972), (80.230, 12.976), (80.226, 12.976)])

    res = RescueDecisionAgent().run(
        detections=[det_dry, det_iso],
        geolocations=[geo_dry, geo_iso],
        road_segments=[],
        graph=graph,
        damage_assessments=[],
        flood_union_wgs=flood_poly,
    )
    recs = res["recommendations"]
    assert len(recs) == 2
    assert recs[0].detection_id == "d2"
    assert recs[0].is_potentially_isolated is True
    assert recs[1].detection_id == "d1"
    assert recs[1].is_potentially_isolated is False
    assert recs[0].priority_score > recs[1].priority_score
