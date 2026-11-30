import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import Settings  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services.inference_service import (  # noqa: E402
    BaseInferenceAdapter,
    InferenceExecutionError,
    InferenceService,
    reset_inference_service,
)
from app.routes.model import get_inference_service as route_get_inf  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.services.video_validation import resolve_safe_path  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from computer_vision.violations.violation_detector import ViolationDetector  # noqa: E402


def _make_sample_mp4(path: Path, frames: int = 8, fps: float = 5.0) -> Path:
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (160, 120))
    assert writer.isOpened(), "Failed to create synthetic MP4 test video with OpenCV."
    for idx in range(frames):
        frame = np.full((120, 160, 3), fill_value=(idx * 20) % 255, dtype=np.uint8)
        writer.write(frame)
    writer.release()
    return path


class FailingAdapter(BaseInferenceAdapter):
    is_mock = False
    mode_name = "real"

    def process_video(self, **kwargs):
        raise InferenceExecutionError("Simulated CUDA OOM during inference")


class TestAIIntegrationBackend(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmpdir.name)
        self.db_path = self.tmp_path / "test_safety.db"
        self.engine = create_engine(
            f"sqlite:///{self.db_path}",
            connect_args={"check_same_thread": False},
        )
        Base.metadata.create_all(bind=self.engine)
        self.SessionTesting = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self.engine,
        )

        self.pkg_dir = self.tmp_path / "missing_pkg"
        self.model_path = self.pkg_dir / "models" / "ppe_yolo11n_exp04_v1.0.0.pt"
        self.upload_dir = self.tmp_path / "uploads"
        self.output_dir = self.tmp_path / "runs"

        self.settings = Settings(
            DATABASE_URL=f"sqlite:///{self.db_path}",
            AI_PACKAGE_DIR=self.pkg_dir,
            AI_MODEL_PATH=self.model_path,
            AI_INFERENCE_ENABLED=False,
            AI_ALLOW_MOCK_INFERENCE=True,
            AI_OUTPUT_DIR=self.output_dir,
            AI_UPLOAD_DIR=self.upload_dir,
            AI_MAX_UPLOAD_MB=10,
            AI_MAX_VIDEO_SECONDS=60,
        )
        self.inference_service = InferenceService(self.settings)

        def override_db():
            db = self.SessionTesting()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_settings] = lambda: self.settings
        app.dependency_overrides[route_get_inf] = lambda: self.inference_service
        reset_inference_service(self.inference_service)
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        reset_inference_service(None)
        app.dependency_overrides.clear()
        self.engine.dispose()
        self.tmpdir.cleanup()

    def test_01_startup_and_health_without_ai_model(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        data = health.json()
        self.assertEqual(data["status"], "healthy")
        self.assertEqual(data["database"], "connected")
        self.assertFalse(data["real_inference_available"])
        self.assertFalse(data["safety_policy"]["production_approved"])
        self.assertTrue(data["safety_policy"]["human_review_required"])
        self.assertFalse(data["safety_policy"]["automatic_alerts"])
        self.assertFalse(data["safety_policy"]["automatic_confirmation"])

    def test_02_legacy_incident_endpoints_preserved(self):
        payload = {
            "event_id": "legacy-evt-001",
            "camera_id": "CAM-01",
            "worker_track_id": 4,
            "violation_type": "NO_HELMET",
            "confidence": None,
            "duration_seconds": 3.5,
        }
        create_res = self.client.post("/incidents/", json=payload)
        self.assertEqual(create_res.status_code, 201)
        inc_id = create_res.json()["id"]
        self.assertIsNone(create_res.json()["confidence"])

        dup_res = self.client.post("/incidents/", json=payload)
        self.assertEqual(dup_res.status_code, 409)

        list_res = self.client.get("/incidents/")
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(len(list_res.json()), 1)

        stats_res = self.client.get("/incidents/stats")
        self.assertEqual(stats_res.status_code, 200)
        self.assertEqual(stats_res.json()["no_helmet"], 1)

        del_res = self.client.delete(f"/incidents/{inc_id}")
        self.assertEqual(del_res.status_code, 200)

    def test_03_model_readiness_and_missing_model_handling(self):
        info = self.client.get("/model/info")
        self.assertEqual(info.status_code, 200)
        body = info.json()
        self.assertEqual(body["model_id"], "EXP04")
        self.assertEqual(body["model_version"], "1.0.0")
        self.assertFalse(body["package_installed"])
        self.assertFalse(body["checkpoint_available"])
        self.assertFalse(body["real_inference_available"])
        self.assertNotIn(str(self.pkg_dir), str(body))
        self.assertEqual(body["frozen_thresholds"]["helmet"], 0.25)
        self.assertEqual(body["frozen_thresholds"]["no_helmet_candidate"], 0.06)

        health = self.client.get("/model/health")
        self.assertEqual(health.status_code, 200)
        self.assertFalse(health.json()["ready"])
        self.assertEqual(health.json()["status"], "mock_only")

        # Never silently fall back to mock when real/auto inference is requested
        video_file = _make_sample_mp4(self.tmp_path / "sample.mp4")
        with video_file.open("rb") as fh:
            resp = self.client.post(
                "/processing/jobs",
                files={"file": ("sample.mp4", fh, "video/mp4")},
                data={"camera_id": "CAM-01", "inference_mode": "auto"},
            )
        self.assertEqual(resp.status_code, 503)
        self.assertIn("unavailable", resp.json()["detail"].lower())
        self.assertNotIn(str(self.pkg_dir), resp.json()["detail"])

        with video_file.open("rb") as fh:
            resp_real = self.client.post(
                "/processing/jobs",
                files={"file": ("sample.mp4", fh, "video/mp4")},
                data={"camera_id": "CAM-01", "inference_mode": "real"},
            )
        self.assertEqual(resp_real.status_code, 503)

    def test_04_video_upload_validation(self):
        bad_ext = self.client.post(
            "/processing/jobs",
            files={"file": ("malware.exe", io.BytesIO(b"MZ123"), "application/octet-stream")},
            data={"inference_mode": "mock"},
        )
        self.assertEqual(bad_ext.status_code, 415)

        empty_mp4 = self.client.post(
            "/processing/jobs",
            files={"file": ("empty.mp4", io.BytesIO(b""), "video/mp4")},
            data={"inference_mode": "mock"},
        )
        self.assertEqual(empty_mp4.status_code, 400)

        corrupt_mp4 = self.client.post(
            "/processing/jobs",
            files={"file": ("../../corrupt.mp4", io.BytesIO(b"not a real video"), "video/mp4")},
            data={"inference_mode": "mock"},
        )
        self.assertEqual(corrupt_mp4.status_code, 422)

    def test_05_mock_processing_job_lifecycle_and_artifacts(self):
        video_file = _make_sample_mp4(self.tmp_path / "site.mp4")
        with video_file.open("rb") as fh:
            create_res = self.client.post(
                "/processing/jobs",
                files={"file": ("site.mp4", fh, "video/mp4")},
                data={"camera_id": "CAM-02", "processing_fps": "5", "inference_mode": "mock"},
            )
        self.assertEqual(create_res.status_code, 202)
        job = create_res.json()
        job_id = job["job_id"]
        self.assertTrue(job["is_mock"])
        self.assertEqual(job["inference_mode"], "mock")

        # BackgroundTask completes within TestClient request cycle
        status_res = self.client.get(f"/processing/jobs/{job_id}")
        self.assertEqual(status_res.status_code, 200)
        status_data = status_res.json()
        self.assertEqual(status_data["status"], "COMPLETED")
        self.assertTrue(status_data["annotated_video_available"])
        self.assertEqual(status_data["annotated_video_url"], f"/processing/jobs/{job_id}/video")
        # Ensure local filesystem paths are not exposed
        serialized = str(status_data)
        self.assertNotIn(str(self.tmp_path), serialized)

        summary_res = self.client.get(f"/processing/jobs/{job_id}/summary")
        self.assertEqual(summary_res.status_code, 200)
        self.assertTrue(summary_res.json()["is_mock"])
        self.assertEqual(summary_res.json()["summary_stats"]["unknown_observations"], 1)

        video_res = self.client.get(f"/processing/jobs/{job_id}/video")
        self.assertEqual(video_res.status_code, 200)
        self.assertGreater(len(video_res.content), 100)

        events_res = self.client.get(f"/processing/jobs/{job_id}/events")
        self.assertEqual(events_res.status_code, 200)
        self.assertEqual(len(events_res.json()), 2)

        incidents_res = self.client.get(f"/processing/jobs/{job_id}/incidents")
        self.assertEqual(incidents_res.status_code, 200)
        # Opening + closing = 1 suspected incident, NOT 2
        self.assertEqual(len(incidents_res.json()), 1)
        inc = incidents_res.json()[0]
        self.assertEqual(inc["lifecycle_status"], "CLOSED")
        self.assertEqual(inc["review_status"], "PENDING_REVIEW")
        self.assertFalse(inc["confirmed_violation"])

        frames_res = self.client.get(f"/processing/jobs/{job_id}/frames?worker_state=UNKNOWN")
        self.assertEqual(frames_res.status_code, 200)
        self.assertEqual(frames_res.json()["total"], 1)
        self.assertEqual(frames_res.json()["items"][0]["helmet_state"], "UNKNOWN")

    def test_06_failed_inference_handling(self):
        # Create dummy package + model files so readiness passes and FailingAdapter runs
        (self.pkg_dir / "computer_vision").mkdir(parents=True, exist_ok=True)
        (self.pkg_dir / "computer_vision" / "__init__.py").write_text("", encoding="utf-8")
        (self.pkg_dir / "computer_vision" / "pipeline.py").write_text("", encoding="utf-8")
        self.model_path.parent.mkdir(parents=True, exist_ok=True)
        self.model_path.write_bytes(b"stub-pt")

        failing_settings = self.settings.model_copy(update={"ai_inference_enabled": True})
        failing_service = InferenceService(failing_settings, real_adapter=FailingAdapter())
        app.dependency_overrides[get_settings] = lambda: failing_settings
        app.dependency_overrides[route_get_inf] = lambda: failing_service

        video_file = _make_sample_mp4(self.tmp_path / "fail.mp4")
        with video_file.open("rb") as fh:
            res = self.client.post(
                "/processing/jobs",
                files={"file": ("fail.mp4", fh, "video/mp4")},
                data={"inference_mode": "real"},
            )
        self.assertEqual(res.status_code, 202)
        job_id = res.json()["job_id"]

        job_status = self.client.get(f"/processing/jobs/{job_id}").json()
        self.assertEqual(job_status["status"], "FAILED")
        self.assertIn("CUDA OOM", job_status["error_message"])

        vid_res = self.client.get(f"/processing/jobs/{job_id}/video")
        self.assertEqual(vid_res.status_code, 409)

    def test_07_event_ingestion_idempotency_closure_isolation_and_review(self):
        open_payload = {
            "schema_version": "1.0.0",
            "event_id": "evt-open-1",
            "event_type": "INCIDENT_OPENED",
            "timestamp_seconds": 3.4,
            "incident": {
                "incident_id": "inc-100",
                "session_id": "sess-A",
                "source_video": "input.mp4",
                "model_id": "EXP04",
                "model_version": "1.0.0",
                "track_id": 1,
                "equipment": "helmet",
                "violation_type": "no-helmet",
                "status": "OPEN",
                "review_status": "PENDING_REVIEW",
                "opened_at_seconds": 3.4,
                "closed_at_seconds": None,
                "duration_seconds": None,
                "negative_observations": 1,
                "peak_negative_ratio": 0.727,
                "human_review_required": True,
                "confirmed_violation": False,
            },
            "human_review_required": True,
            "automatic_alerts": False,
        }

        res1 = self.client.post("/events/incidents", json=open_payload)
        self.assertEqual(res1.status_code, 200)
        self.assertEqual(res1.json()["status"], "ingested")
        self.assertEqual(res1.json()["incident"]["violation_type"], "NO_HELMET")

        # Duplicate event_id -> idempotent
        res_dup = self.client.post("/events/incidents", json=open_payload)
        self.assertEqual(res_dup.status_code, 200)
        self.assertEqual(res_dup.json()["status"], "duplicate")

        # Unknown incident_id on close -> 404
        unknown_close = dict(open_payload)
        unknown_close["event_id"] = "evt-close-unknown"
        unknown_close["event_type"] = "INCIDENT_CLOSED"
        unknown_close["incident"] = {**open_payload["incident"], "incident_id": "inc-missing", "status": "CLOSED"}
        res_unknown = self.client.post("/events/incidents", json=unknown_close)
        self.assertEqual(res_unknown.status_code, 404)

        # Cross-session closure -> 409 session isolation
        wrong_session_close = dict(open_payload)
        wrong_session_close["event_id"] = "evt-close-wrong-sess"
        wrong_session_close["event_type"] = "INCIDENT_CLOSED"
        wrong_session_close["incident"] = {
            **open_payload["incident"],
            "session_id": "sess-B",
            "status": "CLOSED",
        }
        res_iso = self.client.post("/events/incidents", json=wrong_session_close)
        self.assertEqual(res_iso.status_code, 409)

        # Valid closure does NOT auto-confirm violation
        valid_close = dict(open_payload)
        valid_close["event_id"] = "evt-close-1"
        valid_close["event_type"] = "INCIDENT_CLOSED"
        valid_close["timestamp_seconds"] = 7.0
        valid_close["incident"] = {
            **open_payload["incident"],
            "status": "CLOSED",
            "closed_at_seconds": 7.0,
            "duration_seconds": 3.6,
            "closure_reason": "TRACK_LOST",
            "negative_observations": 5,
            "peak_negative_ratio": 0.81,
        }
        res_close = self.client.post("/events/incidents", json=valid_close)
        self.assertEqual(res_close.status_code, 200)
        self.assertEqual(res_close.json()["lifecycle_status"], "CLOSED")
        self.assertFalse(res_close.json()["incident"]["confirmed_violation"])
        self.assertEqual(res_close.json()["incident"]["review_status"], "PENDING_REVIEW")

        # Only 1 suspected incident exists
        all_inc = self.client.get("/suspected-incidents?session_id=sess-A").json()
        self.assertEqual(len(all_inc), 1)

        # Explicit human review required to confirm
        rev_res = self.client.post(
            "/suspected-incidents/inc-100/review",
            json={"decision": "CONFIRMED_VIOLATION", "reviewed_by": "supervisor-1", "review_notes": "Verified"},
        )
        self.assertEqual(rev_res.status_code, 200)
        self.assertTrue(rev_res.json()["confirmed_violation"])
        self.assertEqual(rev_res.json()["review_status"], "CONFIRMED_VIOLATION")

        # Synthetic events route to synthetic_test_workflow & hidden from default events list
        synth_event = dict(open_payload)
        synth_event["event_id"] = "evt-synth-1"
        synth_event["synthetic"] = True
        synth_event["incident"] = {
            **open_payload["incident"],
            "incident_id": "inc-synth-1",
            "session_id": "sess-synth",
            "violation_type": "no-vest",
            "equipment": "vest",
        }
        synth_res = self.client.post("/events/incidents", json=synth_event)
        self.assertEqual(synth_res.status_code, 200)
        self.assertEqual(synth_res.json()["routed_to"], "synthetic_test_workflow")
        self.assertEqual(synth_res.json()["incident"]["violation_type"], "NO_VEST")

        prod_events = self.client.get("/events/incidents").json()
        self.assertTrue(all(not e["is_synthetic"] for e in prod_events))

        # Safety restriction: automatic_alerts=True or confirmed_violation=True rejected
        unsafe_event = dict(open_payload)
        unsafe_event["event_id"] = "evt-unsafe"
        unsafe_event["automatic_alerts"] = True
        self.assertEqual(self.client.post("/events/incidents", json=unsafe_event).status_code, 422)

        # Malformed event payloads: mismatched status/type, invalid violation_type, auto-confirm
        bad_status = dict(open_payload)
        bad_status["event_id"] = "evt-bad-status"
        bad_status["incident"] = {**open_payload["incident"], "status": "CLOSED"}
        self.assertEqual(self.client.post("/events/incidents", json=bad_status).status_code, 422)

        bad_violation = dict(open_payload)
        bad_violation["event_id"] = "evt-bad-viol"
        bad_violation["incident"] = {**open_payload["incident"], "violation_type": "NO_GLOVES"}
        self.assertEqual(self.client.post("/events/incidents", json=bad_violation).status_code, 422)

        auto_confirm = dict(open_payload)
        auto_confirm["event_id"] = "evt-auto-confirm"
        auto_confirm["incident"] = {**open_payload["incident"], "confirmed_violation": True}
        self.assertEqual(self.client.post("/events/incidents", json=auto_confirm).status_code, 422)

    def test_09_package_present_missing_checkpoint_and_artifact_traversal_blocked(self):
        (self.pkg_dir / "computer_vision").mkdir(parents=True, exist_ok=True)
        (self.pkg_dir / "computer_vision" / "__init__.py").write_text("", encoding="utf-8")
        (self.pkg_dir / "computer_vision" / "pipeline.py").write_text("", encoding="utf-8")
        # Model file intentionally absent
        partial_settings = self.settings.model_copy(update={"ai_inference_enabled": True})
        partial_svc = InferenceService(partial_settings)
        app.dependency_overrides[get_settings] = lambda: partial_settings
        app.dependency_overrides[route_get_inf] = lambda: partial_svc

        info = self.client.get("/model/info").json()
        self.assertTrue(info["package_installed"])
        self.assertFalse(info["checkpoint_available"])
        self.assertFalse(info["real_inference_available"])

        with self.assertRaises(HTTPException) as ctx:
            resolve_safe_path(self.output_dir, "../../etc/passwd")
        self.assertEqual(ctx.exception.status_code, 403)

    def test_08_legacy_detector_unknown_state_and_worker_isolation(self):
        # Legacy ViolationDetector must emit UNKNOWN rather than false violation on omission
        detector = ViolationDetector(confidence_threshold=0.5)
        states = detector.classify_worker_state([{"track_id": 1}], [])
        self.assertEqual(states[0]["worker_state"], "UNKNOWN")
        self.assertEqual(states[0]["helmet_state"], "UNKNOWN")
        self.assertEqual(states[0]["vest_state"], "UNKNOWN")
        self.assertEqual(detector.detect_violations([{"track_id": 1}], []), [])

        # Isolated worker imports from AI_PACKAGE_DIR without colliding with root computer_vision
        stub_pkg = self.tmp_path / "computer_vision_v1.0.0"
        (stub_pkg / "computer_vision").mkdir(parents=True, exist_ok=True)
        (stub_pkg / "models").mkdir(parents=True, exist_ok=True)
        stub_pt = stub_pkg / "models" / "ppe_yolo11n_exp04_v1.0.0.pt"
        stub_pt.write_bytes(b"stub")
        (stub_pkg / "computer_vision" / "__init__.py").write_text(
            "from .pipeline import PPEPipeline\n__all__ = ['PPEPipeline']\n",
            encoding="utf-8",
        )
        (stub_pkg / "computer_vision" / "pipeline.py").write_text(
            "from pathlib import Path\n"
            "class PPEPipeline:\n"
            "    init_count = 0\n"
            "    def __init__(self, package_root, device='auto', output_dir='runs'):\n"
            "        PPEPipeline.init_count += 1\n"
            "        self.package_root = Path(package_root)\n"
            "        self.device = device\n"
            "        self.output_dir = Path(output_dir)\n"
            "    def model_info(self):\n"
            "        return {'model_id': 'EXP04', 'device': 'cpu', 'init_count': PPEPipeline.init_count}\n"
            "    def process_video(self, video_path, processing_fps=5.0, save_video=True):\n"
            "        run_dir = self.output_dir / 'stub_run'\n"
            "        run_dir.mkdir(parents=True, exist_ok=True)\n"
            "        out_vid = run_dir / 'annotated.mp4'\n"
            "        out_vid.write_bytes(Path(video_path).read_bytes())\n"
            "        return {\n"
            "            'summary': {'processed_frames': 5, 'init_count': PPEPipeline.init_count},\n"
            "            'run_dir': run_dir,\n"
            "            'video_path': out_vid,\n"
            "            'latency_df': [{'frame': 0, 'ms': 12.5}],\n"
            "            'incidents': [],\n"
            "            'events': [],\n"
            "        }\n",
            encoding="utf-8",
        )

        worker_settings = self.settings.model_copy(
            update={
                "ai_package_dir": stub_pkg,
                "ai_model_path": stub_pt,
                "ai_inference_enabled": True,
                "ai_allow_mock_inference": False,
            }
        )
        worker_svc = InferenceService(worker_settings)
        try:
            vid = _make_sample_mp4(self.tmp_path / "worker_test.mp4")
            adapter = worker_svc.resolve_adapter("real")
            res1 = adapter.process_video(
                video_path=vid,
                session_id="s1",
                camera_id="CAM-01",
                source_video="worker_test.mp4",
                processing_fps=5.0,
                save_video=True,
                output_dir=self.output_dir,
            )
            res2 = adapter.process_video(
                video_path=vid,
                session_id="s2",
                camera_id="CAM-01",
                source_video="worker_test.mp4",
                processing_fps=5.0,
                save_video=True,
                output_dir=self.output_dir,
            )
            # Persistent worker initializes PPEPipeline once across jobs
            self.assertEqual(res1["summary"]["init_count"], 1)
            self.assertEqual(res2["summary"]["init_count"], 1)
            self.assertFalse(res1["is_mock"])
        finally:
            worker_svc.shutdown()


if __name__ == "__main__":
    unittest.main()
