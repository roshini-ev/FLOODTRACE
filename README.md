# FLOODTRACE — Multi-Agent AI Disaster Intelligence Platform

FLOODTRACE is a software-only, multi-agent AI disaster intelligence and emergency response platform built for flood situational awareness, damage assessment, and rescue route prioritization. Initial geographical focus: **Velachery, Chennai, Tamil Nadu, India**.

## Architecture: 5 Specialized AI Agents

All agents execute through a unified mission-processing pipeline (`INPUT DATA -> Vision -> Geolocation -> (Accessibility || Damage Assessment) -> Rescue Decision -> Dashboard & Reports`):

1. **Vision Agent (`backend/app/agents/vision_agent.py`)**
   - Detects people, vehicles, and buildings from uploaded UAV videos, UAV images, and satellite imagery.
   - Supports YOLOv8 (`ultralytics`) when configured via `FLOODTRACE_YOLO_MODEL_PATH`, with a deterministic OpenCV HOG/contour fallback when weights are absent.
   - Produces bounding boxes, confidence scores, video frame timestamps, and annotated media outputs.

2. **Geolocation Agent (`backend/app/agents/geolocation_agent.py`)**
   - Ingests GNSS/GPS and NavIC-compatible CSV/JSON telemetry, synchronizes timestamps, and projects detections to WGS84 (`EPSG:4326`) and UTM Zone 44N (`EPSG:32644`) using `pyproj`.
   - Strictly marks detections as `approximate` or `unlocated` when telemetry or camera pose metadata is unavailable — never fabricates coordinates.

3. **Accessibility Agent (`backend/app/agents/accessibility_agent.py`)**
   - Combines uploaded flood extent masks/GeoJSON with OpenStreetMap road networks (`geopandas` / `shapely`) to classify segments as `flooded`, `potentially_blocked`, or `accessible`.
   - Builds a `NetworkX` road graph weighted by distance and accessibility, distinguishing `estimated` from `verified` ground conditions.

4. **Damage Assessment Agent (`backend/app/agents/damage_agent.py`)**
   - Evaluates building/infrastructure impact and supports before-and-after image comparison.
   - Strictly distinguishes `flood_exposure` from `visible_damage`, `suspected_structural_damage`, and `confirmed_damage` (never classifying a building as structurally damaged solely because floodwater surrounds it).

5. **Rescue Decision Agent (`backend/app/agents/rescue_agent.py`)**
   - Identifies potentially isolated people, computes a deterministic, explainable rescue priority score (0–100), and computes accessible rescue routes via `NetworkX`.

## Vertical, Decision Logic & Assumptions

- **Chosen Vertical:** Disaster Management & Emergency Response (Urban Flood Intelligence — Velachery, Chennai).
- **Deterministic Priority Scoring (0–100):** Combines isolation status (`35` pts if isolated vs `8` pts), flood exposure (`0–25` pts), road accessibility penalty (`0–20` pts), nearby structural damage (`0–10` pts), and detection/geolocation confidence (`0–10` pts), returning a human-readable explanation for every ranked target.
- **Safety & Epistemic Assumptions:**
  - Software-only upload workflow; no live drone or satellite feed is claimed or required.
  - A detected person is labelled `potentially isolated` only when inside a mapped flood polygon, >80m from an accessible road node, or unreachable on the `NetworkX` road graph.
  - Floodwater surrounding a building is classified as `flood_exposure` only, never `confirmed_damage` or `suspected_structural_damage` without structural evidence.
  - Detections without GNSS telemetry are marked `unlocated` (`latitude: null`, `longitude: null`).
  - Demonstration datasets are explicitly tagged `demonstration` / `simulated`.

## Tech Stack

- **Frontend:** React, TypeScript, Vite, Tailwind CSS, MapLibre GL JS
- **Backend:** Python, FastAPI, SQLAlchemy (SQLite), OpenCV, GeoPandas, Shapely, PyProj, NetworkX
- **Testing:** Pytest (backend), Vitest + React Testing Library (frontend)

## Local Development

### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

### Optional YOLOv8 Weights
Model weights are excluded from Git to keep the repository lightweight. To enable YOLOv8 inference, download `yolov8n.pt` (AGPL-3.0 from Ultralytics), install `ultralytics`, and set `FLOODTRACE_YOLO_MODEL_PATH=/path/to/yolov8n.pt`.

## Testing

```bash
# Backend
cd backend && pytest

# Frontend
cd frontend && npm test && npm run build
```

## Deployment

- **Frontend (Vercel):** Set root directory to `frontend`, build command `npm run build`, output directory `dist`, and environment variable `VITE_API_BASE_URL` pointing to the deployed FastAPI backend.
- **Backend (Render):** Configured via `render.yaml` (`uvicorn app.main:app --host 0.0.0.0 --port $PORT`, health check `/api/health`).
