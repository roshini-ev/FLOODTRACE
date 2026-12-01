"""Agent 1 — Vision Agent: Object detection on UAV videos, UAV images, and satellite imagery."""

from __future__ import annotations

import importlib
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from ..config import get_settings


@dataclass
class DetectionItem:
    id: str
    source_file_id: str
    source_filename: str
    frame_index: int
    frame_timestamp_sec: float
    label: str  # person | vehicle | building
    confidence: float
    bbox_x1: float
    bbox_y1: float
    bbox_x2: float
    bbox_y2: float
    image_width: int
    image_height: int
    detector_engine: str
    annotated_media_path: str | None = None


class VisionAgent:
    """Detects people, vehicles, and buildings from uploaded imagery and video."""

    COCO_PERSON_IDS = {0}
    COCO_VEHICLE_IDS = {1, 2, 3, 5, 7}  # bicycle, car, motorcycle, bus, truck

    def __init__(self) -> None:
        self.settings = get_settings()
        self._yolo_model = self._load_yolo_model()
        if hasattr(cv2, "HOGDescriptor"):
            self._hog = cv2.HOGDescriptor()
            self._hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
        else:
            self._hog = None

    def _load_yolo_model(self) -> Any | None:
        model_path = self.settings.yolo_model_path.strip()
        if not model_path or not Path(model_path).exists():
            return None
        try:
            ultralytics = importlib.import_module("ultralytics")
            return ultralytics.YOLO(model_path)
        except Exception:
            return None

    def run(self, mission_id: str, files: list[dict[str, Any]]) -> dict[str, Any]:
        logs: list[str] = []
        detections: list[DetectionItem] = []
        annotated_paths: list[str] = []

        media_files = [
            f for f in files
            if f["file_category"] in {"uav_video", "uav_image", "satellite_image"}
        ]

        if not media_files:
            logs.append("No UAV video, UAV image, or satellite image files uploaded for vision processing.")
            return {
                "detections": [],
                "annotated_paths": [],
                "logs": logs,
                "metrics": {"files_processed": 0, "total_detections": 0},
                "summary": "Skipped: no visual media uploaded.",
                "status": "skipped",
            }

        out_dir = Path(self.settings.output_dir) / mission_id / "annotated"
        out_dir.mkdir(parents=True, exist_ok=True)

        engine_name = "yolov8" if self._yolo_model is not None else "opencv_hog_contour"
        logs.append(f"Vision Agent initialized using engine: {engine_name}")

        for f in media_files:
            path = Path(f["storage_path"])
            if not path.exists():
                logs.append(f"Missing file on disk: {f['filename']}")
                continue

            if f["file_category"] == "uav_video":
                vid_dets, vid_out = self._process_video(mission_id, f, path, out_dir)
                detections.extend(vid_dets)
                annotated_paths.extend(vid_out)
                logs.append(f"Processed video {f['filename']}: {len(vid_dets)} detections.")
            else:
                img_dets, img_out = self._process_image(mission_id, f, path, out_dir)
                detections.extend(img_dets)
                if img_out:
                    annotated_paths.append(img_out)
                logs.append(f"Processed image {f['filename']}: {len(img_dets)} detections.")

        counts = {
            "person": sum(1 for d in detections if d.label == "person"),
            "vehicle": sum(1 for d in detections if d.label == "vehicle"),
            "building": sum(1 for d in detections if d.label == "building"),
        }

        return {
            "detections": detections,
            "annotated_paths": annotated_paths,
            "logs": logs,
            "metrics": {
                "files_processed": len(media_files),
                "total_detections": len(detections),
                "engine": engine_name,
                **counts,
            },
            "summary": (
                f"Detected {counts['person']} people, {counts['vehicle']} vehicles, "
                f"and {counts['building']} buildings across {len(media_files)} media file(s)."
            ),
            "status": "completed",
        }

    def _process_image(
        self, mission_id: str, file_meta: dict[str, Any], path: Path, out_dir: Path
    ) -> tuple[list[DetectionItem], str | None]:
        image = cv2.imread(str(path))
        if image is None:
            return [], None

        dets = self._detect_frame(
            image=image,
            source_file_id=file_meta["id"],
            source_filename=file_meta["filename"],
            frame_index=0,
            timestamp_sec=0.0,
        )
        annotated = self._annotate_frame(image, dets, timestamp_sec=0.0)
        out_path = out_dir / f"annotated_{file_meta['id']}.jpg"
        cv2.imwrite(str(out_path), annotated)
        for d in dets:
            d.annotated_media_path = str(out_path)
        return dets, str(out_path)

    def _process_video(
        self, mission_id: str, file_meta: dict[str, Any], path: Path, out_dir: Path
    ) -> tuple[list[DetectionItem], list[str]]:
        cap = cv2.VideoCapture(str(path))
        if not cap.isOpened():
            return [], []

        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        step = max(int(round(fps)), 1)  # ~1 frame per second
        max_samples = 15

        all_dets: list[DetectionItem] = []
        out_paths: list[str] = []
        sampled = 0
        frame_idx = 0

        while sampled < max_samples:
            if total_frames > 0 and frame_idx >= total_frames:
                break
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            ok, frame = cap.read()
            if not ok or frame is None:
                break

            ts = round(frame_idx / fps, 2)
            dets = self._detect_frame(
                image=frame,
                source_file_id=file_meta["id"],
                source_filename=file_meta["filename"],
                frame_index=frame_idx,
                timestamp_sec=ts,
            )
            if dets or sampled == 0:
                annotated = self._annotate_frame(frame, dets, timestamp_sec=ts)
                out_path = out_dir / f"annotated_{file_meta['id']}_f{frame_idx}.jpg"
                cv2.imwrite(str(out_path), annotated)
                out_paths.append(str(out_path))
                for d in dets:
                    d.annotated_media_path = str(out_path)
            all_dets.extend(dets)
            sampled += 1
            frame_idx += step

        cap.release()
        return all_dets, out_paths

    def _detect_frame(
        self,
        image: np.ndarray,
        source_file_id: str,
        source_filename: str,
        frame_index: int,
        timestamp_sec: float,
    ) -> list[DetectionItem]:
        h, w = image.shape[:2]
        items: list[DetectionItem] = []

        if self._yolo_model is not None:
            results = self._yolo_model.predict(
                image, conf=self.settings.yolo_confidence, verbose=False
            )
            for res in results:
                for box in res.boxes:
                    cls_id = int(box.cls[0])
                    conf = float(box.conf[0])
                    x1, y1, x2, y2 = [float(v) for v in box.xyxy[0].tolist()]
                    if cls_id in self.COCO_PERSON_IDS:
                        label = "person"
                    elif cls_id in self.COCO_VEHICLE_IDS:
                        label = "vehicle"
                    else:
                        continue
                    items.append(
                        DetectionItem(
                            id=f"det_{uuid.uuid4().hex[:12]}",
                            source_file_id=source_file_id,
                            source_filename=source_filename,
                            frame_index=frame_index,
                            frame_timestamp_sec=timestamp_sec,
                            label=label,
                            confidence=round(conf, 3),
                            bbox_x1=round(x1, 1),
                            bbox_y1=round(y1, 1),
                            bbox_x2=round(x2, 1),
                            bbox_y2=round(y2, 1),
                            image_width=w,
                            image_height=h,
                            detector_engine="yolov8",
                        )
                    )
            # Also run structural contour detection for buildings (not in COCO)
            items.extend(
                self._detect_buildings_opencv(
                    image, source_file_id, source_filename, frame_index, timestamp_sec, "yolov8+opencv"
                )
            )
            return items

        # Deterministic OpenCV fallback (no model weights required)
        items.extend(
            self._detect_people_opencv(image, source_file_id, source_filename, frame_index, timestamp_sec)
        )
        items.extend(
            self._detect_vehicles_opencv(image, source_file_id, source_filename, frame_index, timestamp_sec)
        )
        items.extend(
            self._detect_buildings_opencv(
                image, source_file_id, source_filename, frame_index, timestamp_sec, "opencv_hog_contour"
            )
        )
        return items

    def _detect_people_opencv(
        self,
        image: np.ndarray,
        source_file_id: str,
        source_filename: str,
        frame_index: int,
        timestamp_sec: float,
    ) -> list[DetectionItem]:
        h, w = image.shape[:2]
        results: list[DetectionItem] = []

        # 1. HOG upright people detector (when frame is large enough and HOGDescriptor is available)
        if self._hog is not None and w >= 128 and h >= 128:
            rects, weights = self._hog.detectMultiScale(
                image, winStride=(8, 8), padding=(8, 8), scale=1.05
            )
            for (x, y, bw, bh), weight in zip(rects, weights):
                conf = float(min(0.95, max(0.42, 0.5 + 0.15 * float(weight))))
                results.append(
                    DetectionItem(
                        id=f"det_{uuid.uuid4().hex[:12]}",
                        source_file_id=source_file_id,
                        source_filename=source_filename,
                        frame_index=frame_index,
                        frame_timestamp_sec=timestamp_sec,
                        label="person",
                        confidence=round(conf, 3),
                        bbox_x1=float(x),
                        bbox_y1=float(y),
                        bbox_x2=float(x + bw),
                        bbox_y2=float(y + bh),
                        image_width=w,
                        image_height=h,
                        detector_engine="opencv_hog_contour",
                    )
                )

        # 2. High-visibility / aerial person cluster heuristic (orange/red/yellow vests or isolated small blobs)
        if not results:
            hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
            # High-visibility rescue / clothing hues (orange/red/bright yellow)
            mask1 = cv2.inRange(hsv, np.array([0, 120, 100]), np.array([25, 255, 255]))
            mask2 = cv2.inRange(hsv, np.array([165, 120, 100]), np.array([180, 255, 255]))
            mask = cv2.bitwise_or(mask1, mask2)
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            img_area = float(w * h)
            for cnt in contours:
                area = cv2.contourArea(cnt)
                if 0.0002 * img_area <= area <= 0.025 * img_area:
                    x, y, bw, bh = cv2.boundingRect(cnt)
                    aspect = bh / max(bw, 1)
                    if 0.4 <= aspect <= 3.5:
                        results.append(
                            DetectionItem(
                                id=f"det_{uuid.uuid4().hex[:12]}",
                                source_file_id=source_file_id,
                                source_filename=source_filename,
                                frame_index=frame_index,
                                frame_timestamp_sec=timestamp_sec,
                                label="person",
                                confidence=0.58,
                                bbox_x1=float(x),
                                bbox_y1=float(y),
                                bbox_x2=float(x + bw),
                                bbox_y2=float(y + bh),
                                image_width=w,
                                image_height=h,
                                detector_engine="opencv_hog_contour",
                            )
                        )
        return results[:25]

    @staticmethod
    def _build_detection(
        *,
        source_file_id: str,
        source_filename: str,
        frame_index: int,
        timestamp_sec: float,
        label: str,
        confidence: float,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        width: int,
        height: int,
        engine_name: str,
    ) -> DetectionItem:
        return DetectionItem(
            id=f"det_{uuid.uuid4().hex[:12]}",
            source_file_id=source_file_id,
            source_filename=source_filename,
            frame_index=frame_index,
            frame_timestamp_sec=timestamp_sec,
            label=label,
            confidence=round(confidence, 3),
            bbox_x1=round(x1, 1),
            bbox_y1=round(y1, 1),
            bbox_x2=round(x2, 1),
            bbox_y2=round(y2, 1),
            image_width=width,
            image_height=height,
            detector_engine=engine_name,
        )

    @staticmethod
    def _extract_edge_contours(
        image: np.ndarray,
        blur_ksize: tuple[int, int],
        low_thresh: int,
        high_thresh: int,
        morph_ksize: tuple[int, int],
    ) -> list[np.ndarray]:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(cv2.GaussianBlur(gray, blur_ksize, 0), low_thresh, high_thresh)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, morph_ksize)
        closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel)
        contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        return list(contours)

    def _detect_vehicles_opencv(
        self,
        image: np.ndarray,
        source_file_id: str,
        source_filename: str,
        frame_index: int,
        timestamp_sec: float,
    ) -> list[DetectionItem]:
        h, w = image.shape[:2]
        img_area = float(w * h)
        contours = self._extract_edge_contours(image, (5, 5), 60, 160, (5, 5))

        results: list[DetectionItem] = []
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if 0.004 * img_area <= area <= 0.045 * img_area:
                x, y, bw, bh = cv2.boundingRect(cnt)
                ratio = max(bw, bh) / max(min(bw, bh), 1)
                rect_fill = area / max(bw * bh, 1)
                if 1.3 <= ratio <= 3.2 and rect_fill >= 0.45:
                    results.append(
                        self._build_detection(
                            source_file_id=source_file_id,
                            source_filename=source_filename,
                            frame_index=frame_index,
                            timestamp_sec=timestamp_sec,
                            label="vehicle",
                            confidence=0.54,
                            x1=float(x),
                            y1=float(y),
                            x2=float(x + bw),
                            y2=float(y + bh),
                            width=w,
                            height=h,
                            engine_name="opencv_hog_contour",
                        )
                    )
        return results[:15]

    def _detect_buildings_opencv(
        self,
        image: np.ndarray,
        source_file_id: str,
        source_filename: str,
        frame_index: int,
        timestamp_sec: float,
        engine_name: str,
    ) -> list[DetectionItem]:
        h, w = image.shape[:2]
        img_area = float(w * h)
        contours = self._extract_edge_contours(image, (7, 7), 50, 150, (9, 9))

        results: list[DetectionItem] = []
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if 0.05 * img_area <= area <= 0.45 * img_area:
                x, y, bw, bh = cv2.boundingRect(cnt)
                rect_fill = area / max(bw * bh, 1)
                if rect_fill >= 0.5:
                    results.append(
                        self._build_detection(
                            source_file_id=source_file_id,
                            source_filename=source_filename,
                            frame_index=frame_index,
                            timestamp_sec=timestamp_sec,
                            label="building",
                            confidence=0.61,
                            x1=float(x),
                            y1=float(y),
                            x2=float(x + bw),
                            y2=float(y + bh),
                            width=w,
                            height=h,
                            engine_name=engine_name,
                        )
                    )
        return results[:12]

    def _annotate_frame(
        self, image: np.ndarray, detections: list[DetectionItem], timestamp_sec: float
    ) -> np.ndarray:
        canvas = image.copy()
        colors = {
            "person": (68, 68, 239),    # Red-orange BGR
            "vehicle": (246, 130, 59),  # Blue BGR
            "building": (11, 158, 245), # Amber BGR
        }
        for d in detections:
            color = colors.get(d.label, (200, 200, 200))
            p1 = (int(d.bbox_x1), int(d.bbox_y1))
            p2 = (int(d.bbox_x2), int(d.bbox_y2))
            cv2.rectangle(canvas, p1, p2, color, 2)
            text = f"{d.label} {d.confidence:.2f}"
            cv2.putText(
                canvas,
                text,
                (p1[0], max(16, p1[1] - 6)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                color,
                2,
                cv2.LINE_AA,
            )

        cv2.putText(
            canvas,
            f"FLOODTRACE t={timestamp_sec:.2f}s | det={len(detections)}",
            (12, 24),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )
        return canvas
