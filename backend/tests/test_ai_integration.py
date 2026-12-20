import hashlib
import io
import os
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient
from pydantic import ValidationError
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
from app.models.ai_monitoring import FrameObservation, IncidentLifecycleEvent, ProcessingSession, SuspectedIncident  # noqa: E402
from app.main import app  # noqa: E402
from app.services.inference_service import (  # noqa: E402
    BaseInferenceAdapter,
    EXP04_MODEL_SPEC,
    InferenceExecutionError,
    InferenceService,
    reset_inference_service,
)
from app.routes.model import get_inference_service as route_get_inf  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.services.video_validation import resolve_safe_path  # noqa: E402
from app.services.frame_records import load_frame_records, observations_from_frame_records  # noqa: E402
from app.services.event_ingestion_service import coerce_raw_event_payload, ingest_lifecycle_event  # noqa: E402
from app.services.processing_service import _browser_compatible_video, execute_processing_job  # noqa: E402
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


class FixedResultAdapter(BaseInferenceAdapter):
    is_mock = True
    mode_name = "mock"

    def __init__(self, result):
        self.result = result

    def process_video(self, **kwargs):
        return self.result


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
        (stub_pkg / "configs").mkdir(parents=True, exist_ok=True)
        stub_pt = stub_pkg / "models" / "ppe_yolo11n_exp04_v1.0.0.pt"
        stub_pt.write_bytes(b"stub")
        config_path = stub_pkg / "configs" / "final_model_config_v1.0.0.json"
        config_path.write_text("release: test-fixture\n", encoding="utf-8")
        model_sha = hashlib.sha256(stub_pt.read_bytes()).hexdigest()
        config_sha = hashlib.sha256(config_path.read_bytes()).hexdigest()
        (stub_pkg / "computer_vision" / "__init__.py").write_text(
            "from .pipeline import PPEPipeline\n__all__ = ['PPEPipeline']\n",
            encoding="utf-8",
        )
        pipeline_source = (
            "from pathlib import Path\n"
            "import json\n"
            "import os, time\n"
            "class PPEPipeline:\n"
            "    init_count = 0\n"
            "    def __init__(self, package_root, model_path, device='auto', output_dir='runs'):\n"
            "        print('initializing EXP04 model')\n"
            "        if os.environ.get('FAKE_EXP04_INIT_FAIL'): raise RuntimeError('simulated model initialization failure')\n"
            "        time.sleep(float(os.environ.get('FAKE_EXP04_INIT_DELAY', '0')))\n"
            "        PPEPipeline.init_count += 1\n"
            "        self.package_root = Path(package_root)\n"
            "        self.model_path = Path(model_path)\n"
            "        self.device = device\n"
            "        self._output_dir = Path(output_dir)\n"
            "    @property\n"
            "    def output_dir(self): return self._output_dir\n"
            "    def model_info(self):\n"
            "        print('model metadata ready')\n"
            "        return {'model_id':'EXP04','model_version':'1.0.0','device':'cpu','model_sha256':'__MODEL_SHA__','configuration_sha256':'__CONFIG_SHA__','class_names':{0:'helmet',1:'no-helmet',2:'no-vest',3:'person',4:'vest'},'production_approved':False,'human_review_required':True,'automatic_alerts':False,'automatic_confirmation':False}\n"
            "    def process_video(self, video_path, processing_fps=5.0, save_video=True):\n"
            "        for _ in range(1000): print('processing frame 1/1 ' + 'progress ' * 32)\n"
            "        if Path(video_path).name == 'slow.mp4': time.sleep(1.0)\n"
            "        session_id = 'stub-' + str(PPEPipeline.init_count) + '-' + str(int(time.time() * 1000000))\n"
            "        run_dir = self.output_dir / Path(video_path).stem / session_id\n"
            "        run_dir.mkdir(parents=True, exist_ok=True)\n"
            "        out_vid = run_dir / 'annotated.mp4'\n"
            "        out_vid.write_bytes(Path(video_path).read_bytes())\n"
            "        (run_dir / 'frame_records.json').write_text(json.dumps([{'source_frame':0,'processed_frame':0,'timestamp_seconds':0.0,'workers':[{'track_id':3,'bbox':[1,2,30,40],'confidence':0.8,'raw_ppe_states':{'helmet':'PRESENT','vest':'UNKNOWN'},'temporal_helmet_state':'PRESENT','temporal_vest_state':'UNKNOWN','temporal_overall_state':'UNKNOWN'}]}]))\n"
            "        return {'summary':{'session_id':session_id,'processed_frames':1,'worker_observations':1,'distinct_track_ids':[3],'raw_state_distribution':{},'temporal_state_distribution':{'UNKNOWN':1},'suspected_incidents':0,'lifecycle_events':0,'confirmed_violations':0,'source_complete':True,'end_to_end_fps':5.0,'real_time_factor':1.0,'latency':{},'model_id':'EXP04','model_version':'1.0.0','model_sha256':'__MODEL_SHA__','configuration_sha256':'__CONFIG_SHA__'},'run_dir':run_dir,'video_path':out_vid,'latency_df':[],'incidents':[],'events':[]}\n"
        ).replace("__MODEL_SHA__", model_sha).replace("__CONFIG_SHA__", config_sha)
        (stub_pkg / "computer_vision" / "pipeline.py").write_text(pipeline_source, encoding="utf-8")

        worker_settings = self.settings.model_copy(
            update={
                "ai_package_dir": stub_pkg,
                "ai_model_path": stub_pt,
                "ai_inference_enabled": True,
                "ai_allow_mock_inference": False,
            }
        )
        expected_hash_patch = patch.dict(EXP04_MODEL_SPEC, {"expected_model_sha256": model_sha, "expected_config_sha256": config_sha})
        expected_hash_patch.start()
        worker_svc = InferenceService(worker_settings)
        try:
            vid = _make_sample_mp4(self.tmp_path / "worker_test.mp4")
            adapter = worker_svc.resolve_adapter("real")
            self.assertEqual(worker_svc.get_model_health().status, "degraded")
            self.assertFalse(worker_svc.get_model_health().real_inference_available)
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
            # Progress prints never corrupt the JSON protocol; state is extracted from frame_records.
            self.assertEqual(res1["summary"]["processed_frames"], 1)
            self.assertEqual(res2["summary"]["processed_frames"], 1)
            self.assertEqual(res1["observations"][0]["worker_track_id"], 3)
            self.assertEqual(res1["observations"][0]["worker_state"], "UNKNOWN")
            self.assertIsNone(res1["observations"][0]["helmet_confidence"])
            self.assertNotEqual(res1["run_dir"], res2["run_dir"])
            self.assertTrue(worker_svc.real_adapter.is_initialized())
            self.assertTrue(worker_svc.get_model_health().real_inference_available)
            self.assertFalse(res1["is_mock"])

            slow = self.tmp_path / "slow.mp4"
            slow.write_bytes(b"slow-input")
            worker_svc.settings.ai_worker_processing_timeout_seconds = 0.1
            with self.assertRaises(InferenceExecutionError):
                adapter.process_video(
                    video_path=slow, session_id="slow-session", camera_id=None,
                    source_video="slow.mp4", processing_fps=5.0, save_video=False,
                    output_dir=self.output_dir,
                )
            self.assertFalse(worker_svc.real_adapter.is_initialized())

            startup_settings = worker_settings.model_copy(update={"ai_worker_startup_timeout_seconds": 0.05})
            startup_service = InferenceService(startup_settings)
            os.environ["FAKE_EXP04_INIT_DELAY"] = "0.5"
            try:
                with self.assertRaises(InferenceExecutionError):
                    startup_service.real_adapter.process_video(
                        video_path=vid, session_id="startup-timeout", camera_id=None,
                        source_video="worker_test.mp4", processing_fps=5.0,
                        save_video=False, output_dir=self.output_dir,
                    )
            finally:
                os.environ.pop("FAKE_EXP04_INIT_DELAY", None)
                startup_service.shutdown()

            failure_service = InferenceService(worker_settings)
            os.environ["FAKE_EXP04_INIT_FAIL"] = "1"
            try:
                with self.assertRaises(InferenceExecutionError):
                    failure_service.real_adapter.process_video(
                        video_path=vid, session_id="startup-failure", camera_id=None,
                        source_video="worker_test.mp4", processing_fps=5.0,
                        save_video=False, output_dir=self.output_dir,
                    )
                self.assertTrue(failure_service.real_adapter.initialization_error)
                self.assertFalse(failure_service.real_adapter.is_initialized())
            finally:
                os.environ.pop("FAKE_EXP04_INIT_FAIL", None)
                failure_service.shutdown()
        finally:
            worker_svc.shutdown()
            expected_hash_patch.stop()

    def test_10_exp04_frame_records_fixture_preserves_temporal_unknown(self):
        fixture = BACKEND_DIR / "tests" / "fixtures" / "frame_records_sample.json"
        import json
        records = json.loads(fixture.read_text(encoding="utf-8"))
        observations = observations_from_frame_records(records)
        self.assertEqual(len(observations), 1)
        self.assertEqual(observations[0]["frame_index"], 10)
        self.assertEqual(observations[0]["worker_track_id"], 7)
        self.assertEqual(observations[0]["worker_state"], "UNKNOWN")
        self.assertEqual(observations[0]["helmet_state"], "UNKNOWN")
        self.assertEqual(observations[0]["vest_state"], "PRESENT")
        self.assertIsNone(observations[0]["vest_confidence"])
        self.assertEqual(observations[0]["raw_observation"]["frame"]["raw_detection_count"], 4)
        self.assertEqual(observations[0]["raw_observation"]["worker"]["track_id"], 7)

    def test_exp04_model_metadata_class_names_and_alias_validation(self):
        """Cover the actual model_info shape plus strict compatibility failures."""
        package = self.tmp_path / "metadata-package"
        model = package / "models" / "ppe_yolo11n_exp04_v1.0.0.pt"
        config = package / "configs" / "final_model_config_v1.0.0.json"
        model.parent.mkdir(parents=True)
        config.parent.mkdir(parents=True)
        model.write_bytes(b"model")
        config.write_text('{"frozen": true}', encoding="utf-8")
        model_hash = hashlib.sha256(model.read_bytes()).hexdigest()
        config_hash = hashlib.sha256(config.read_bytes()).hexdigest()
        info = {
            "model_id": "EXP04", "model_version": "1.0.0",
            "model_sha256": model_hash, "configuration_sha256": config_hash,
            "class_names": {0: "helmet", 1: "no-helmet", 2: "no-vest", 3: "person", 4: "vest"},
            "production_approved": False, "human_review_required": True,
            "automatic_alerts": False, "automatic_confirmation": False,
        }
        adapter = InferenceService(self.settings).real_adapter
        with patch.dict(EXP04_MODEL_SPEC, {"expected_model_sha256": model_hash, "expected_config_sha256": config_hash}):
            self.assertEqual(adapter._verify_model_info(info, package, model)["model_id"], "EXP04")
            string_keys = {**info, "class_names": {str(k): v for k, v in info["class_names"].items()}}
            self.assertEqual(adapter._verify_model_info(string_keys, package, model)["model_version"], "1.0.0")
            invalid_cases = [
                {key: value for key, value in info.items() if key != "class_names"},
                {**info, "class_names": {0: "helmet"}},
                {**info, "model_id": "OTHER"},
                {**info, "model_version": "9.9.9"},
                {**info, "model_sha256": "0" * 64},
                {**info, "configuration_sha256": "0" * 64},
                {**info, "class_mapping": {0: "wrong"}},
                {**info, "automatic_alerts": True},
            ]
            for invalid in invalid_cases:
                with self.subTest(invalid=invalid):
                    with self.assertRaises(InferenceExecutionError):
                        adapter._verify_model_info(invalid, package, model)

    def test_frame_records_missing_file_is_an_inference_error(self):
        with self.assertRaisesRegex(ValueError, "missing frame_records.json"):
            load_frame_records(self.tmp_path)


    def test_11_pipeline_session_ids_map_to_application_session_and_keep_raw_event(self):
        db = self.SessionTesting()
        app_session = "app-session-1"
        db.add(ProcessingSession(
            session_id=app_session, job_id="job-session-1", source_video="clip.mp4",
            model_id="EXP04", model_version="1.0.0", inference_mode="real",
            is_mock=False, status="RUNNING", processing_fps=5.0,
            production_approved=False, human_review_required=True,
            automatic_alerts=False, automatic_confirmation=False,
        ))
        db.commit()
        incident_id = "incident-session-map"
        for event_type, status, event_id, timestamp in [
            ("INCIDENT_OPENED", "OPEN", "pipe-open", 1.0),
            ("INCIDENT_CLOSED", "CLOSED", "pipe-close", 3.0),
        ]:
            raw = {
                "schema_version": "1.0.0", "event_id": event_id,
                "event_type": event_type, "timestamp_seconds": timestamp,
                "incident": {
                    "incident_id": incident_id, "session_id": "pipeline-session-99",
                    "source_video": "clip.mp4", "model_id": "EXP04", "model_version": "1.0.0",
                    "track_id": 4, "equipment": "helmet", "violation_type": "no-helmet",
                    "status": status, "review_status": "PENDING_REVIEW", "opened_at_seconds": 1.0,
                    "closed_at_seconds": 3.0 if status == "CLOSED" else None,
                    "duration_seconds": 2.0 if status == "CLOSED" else None,
                    "negative_observations": 2, "peak_negative_ratio": 0.7,
                    "human_review_required": True, "confirmed_violation": False,
                },
                "human_review_required": True, "automatic_alerts": False,
            }
            model = coerce_raw_event_payload(
                raw, fallback_session_id=app_session, fallback_source_video="clip.mp4",
                fallback_camera_id=None, application_session_id=app_session,
            )
            ingest_lifecycle_event(
                db, model, commit=False,
                original_payload={"pipeline_session_id": "pipeline-session-99", "event": raw},
            )
        db.commit()
        events = db.query(IncidentLifecycleEvent).order_by(IncidentLifecycleEvent.timestamp_seconds).all()
        suspected = db.query(SuspectedIncident).filter_by(incident_id=incident_id).one()
        self.assertEqual(len(events), 2)
        self.assertTrue(all(event.session_id == app_session for event in events))
        self.assertEqual(events[0].payload["pipeline_session_id"], "pipeline-session-99")
        self.assertEqual(events[0].payload["event"]["incident"]["session_id"], "pipeline-session-99")
        self.assertEqual(suspected.session_id, app_session)
        self.assertEqual(suspected.lifecycle_status, "CLOSED")
        db.close()

    def _run_fixed_result_job(self, job_id, result):
        input_dir = self.upload_dir / job_id
        input_dir.mkdir(parents=True, exist_ok=True)
        (input_dir / "input.mp4").write_bytes(b"test-video")
        db = self.SessionTesting()
        db.add(ProcessingSession(
            session_id=f"sess-{job_id}", job_id=job_id, source_video="input.mp4",
            model_id="EXP04", model_version="1.0.0", inference_mode="mock",
            is_mock=True, status="PENDING", processing_fps=5.0,
            input_artifact_relpath=f"{job_id}/input.mp4", output_dir_relpath=job_id,
            production_approved=False, human_review_required=True,
            automatic_alerts=False, automatic_confirmation=False,
        ))
        db.commit()
        db.close()
        adapter = FixedResultAdapter(result)
        svc = InferenceService(self.settings, mock_adapter=adapter)
        execute_processing_job(job_id, self.SessionTesting, settings=self.settings, inference_service=svc)
        db = self.SessionTesting()
        session = db.query(ProcessingSession).filter_by(job_id=job_id).one()
        return db, session

    def test_13_incident_gets_its_own_evidence_image_url(self):
        job_id = "job-evidence"
        run_dir = self.output_dir / job_id
        (run_dir / "evidence").mkdir(parents=True)
        (run_dir / "evidence" / "inc-ev_annotated.jpg").write_bytes(b"jpg-annotated")
        (run_dir / "evidence" / "inc-ev_original.jpg").write_bytes(b"jpg-original")
        evidence_index = [{
            "incident_id": "inc-ev", "event_id": "evt-ev", "source_frame": 10, "timestamp_seconds": 2.0,
            "original_image": "evidence/inc-ev_original.jpg", "annotated_image": "evidence/inc-ev_annotated.jpg",
        }]
        event = {
            "schema_version": "1.0.0", "event_id": "evt-ev", "event_type": "INCIDENT_OPENED", "timestamp_seconds": 2.0,
            "incident": {
                "incident_id": "inc-ev", "session_id": "pipe", "source_video": "input.mp4", "model_id": "EXP04",
                "model_version": "1.0.0", "track_id": 1, "equipment": "helmet", "violation_type": "no-helmet",
                "status": "OPEN", "review_status": "PENDING_REVIEW", "opened_at_seconds": 2.0,
                "negative_observations": 4, "peak_negative_ratio": 0.8,
                "human_review_required": True, "confirmed_violation": False,
            },
            "human_review_required": True, "automatic_alerts": False,
        }
        result = {"summary": {"source_complete": True}, "events": [event], "observations": [],
                  "video_path": None, "run_dir": str(run_dir), "evidence_index": evidence_index}
        db, session = self._run_fixed_result_job(job_id, result)
        self.assertEqual(session.status, "COMPLETED", session.error_message)
        incident = db.query(SuspectedIncident).filter_by(incident_id="inc-ev").one()
        refs = incident.evidence_references
        db.close()
        self.assertEqual(refs["job_id"], job_id)
        self.assertEqual(refs["evidence_timestamp_seconds"], 2.0)
        image = self.client.get(refs["annotated_image_url"])
        self.assertEqual(image.status_code, 200)
        self.assertEqual(image.content, b"jpg-annotated")
        self.assertEqual(self.client.get(refs["original_image_url"]).content, b"jpg-original")

    def test_12_incomplete_video_never_completes_successfully(self):
        result = {"summary": {"source_complete": False, "processed_frames": 2}, "events": [], "observations": [], "video_path": None}
        db, session = self._run_fixed_result_job("job-incomplete", result)
        self.assertEqual(session.status, "FAILED")
        self.assertEqual(session.source_completion_status, "INCOMPLETE")
        self.assertIn("incomplete", session.error_message.lower())
        db.close()

    def test_non_boolean_source_completion_cannot_be_reported_as_success(self):
        result = {"summary": {"source_complete": "false"}, "events": [], "observations": [], "video_path": None}
        db, session = self._run_fixed_result_job("job-invalid-completion", result)
        self.assertEqual(session.status, "FAILED")
        self.assertIn("source_complete must be a boolean", session.error_message)
        db.close()

    def test_13_event_failure_rolls_back_partial_job_persistence(self):
        open_event = {
            "event_id": "atomic-open", "event_type": "INCIDENT_OPENED", "timestamp_seconds": 1.0,
            "incident": {"incident_id": "atomic-incident", "session_id": "pipeline-session",
                "track_id": 1, "equipment": "helmet", "violation_type": "no-helmet", "status": "OPEN",
                "opened_at_seconds": 1.0, "negative_observations": 1, "human_review_required": True,
                "confirmed_violation": False}, "human_review_required": True, "automatic_alerts": False,
        }
        invalid_close = {
            **open_event, "event_id": "atomic-close", "event_type": "INCIDENT_CLOSED", "timestamp_seconds": 2.0,
            "incident": {**open_event["incident"], "status": "CLOSED", "closed_at_seconds": 2.0,
                "violation_type": "NO_GLOVES"},
        }
        result = {"summary": {"source_complete": True}, "events": [open_event, invalid_close], "observations": [], "video_path": None}
        db, session = self._run_fixed_result_job("job-atomic", result)
        self.assertEqual(session.status, "FAILED")
        self.assertEqual(db.query(IncidentLifecycleEvent).count(), 0)
        self.assertEqual(db.query(SuspectedIncident).count(), 0)
        db.close()

    def test_14_processing_rate_rejects_nonfinite_and_nonvalidated_fps(self):
        video = _make_sample_mp4(self.tmp_path / "fps.mp4")
        for rate in ("nan", "inf", "4"):
            with video.open("rb") as handle:
                response = self.client.post(
                    "/processing/jobs", files={"file": ("fps.mp4", handle, "video/mp4")},
                    data={"processing_fps": rate, "inference_mode": "mock"},
                )
            self.assertEqual(response.status_code, 422)

    def test_ai_settings_reject_nonvalidated_rate_and_nonfinite_timeouts(self):
        for values in [
            {"AI_PROCESSING_FPS": float("nan")},
            {"AI_PROCESSING_FPS": 10.0},
            {"AI_WORKER_STARTUP_TIMEOUT_SECONDS": float("inf")},
            {"AI_WORKER_PROCESSING_TIMEOUT_SECONDS": float("nan")},
        ]:
            with self.subTest(values=values), self.assertRaises(ValidationError):
                Settings(**values)

    def test_processing_job_maps_pipeline_events_and_frames_to_application_session(self):
        incident_id = "job-mapped-incident"
        def make_event(event_id, event_type, status, timestamp):
            return {
                "schema_version": "1.0.0",
                "event_id": event_id,
                "event_type": event_type,
                "timestamp_seconds": timestamp,
                "incident": {
                    "incident_id": incident_id,
                    "session_id": "pipeline-generated-session",
                    "source_video": "input.mp4",
                    "model_id": "EXP04",
                    "model_version": "1.0.0",
                    "track_id": 8,
                    "equipment": "helmet",
                    "violation_type": "no-helmet",
                    "status": status,
                    "opened_at_seconds": 1.0,
                    "closed_at_seconds": 3.0 if status == "CLOSED" else None,
                    "duration_seconds": 2.0 if status == "CLOSED" else None,
                    "negative_observations": 2,
                    "peak_negative_ratio": 0.7,
                    "human_review_required": True,
                    "confirmed_violation": False,
                },
                "human_review_required": True,
                "automatic_alerts": False,
            }

        result = {
            "summary": {"source_complete": True},
            "events": [
                make_event("mapped-open", "INCIDENT_OPENED", "OPEN", 1.0),
                make_event("mapped-close", "INCIDENT_CLOSED", "CLOSED", 3.0),
            ],
            "observations": [{
                "frame_index": 4,
                "timestamp_seconds": 0.8,
                "worker_track_id": 8,
                "worker_state": "UNKNOWN",
                "helmet_state": "UNKNOWN",
                "vest_state": "PRESENT",
            }],
            "video_path": None,
        }
        db, session = self._run_fixed_result_job("job-session-map", result)
        lifecycle_events = db.query(IncidentLifecycleEvent).all()
        incident = db.query(SuspectedIncident).filter_by(incident_id=incident_id).one()
        frame = db.query(FrameObservation).one()
        self.assertEqual(session.status, "COMPLETED")
        self.assertEqual(len(lifecycle_events), 2)
        self.assertTrue(all(event.session_id == session.session_id for event in lifecycle_events))
        self.assertEqual(incident.session_id, session.session_id)
        self.assertEqual(incident.lifecycle_status, "CLOSED")
        self.assertEqual(
            lifecycle_events[0].payload["event"]["incident"]["session_id"],
            "pipeline-generated-session",
        )
        self.assertEqual(lifecycle_events[0].payload["pipeline_session_id"], "pipeline-generated-session")
        self.assertEqual(frame.session_id, session.session_id)
        self.assertEqual(frame.worker_state, "UNKNOWN")
        db.close()

    def test_browser_video_delivery_requires_h264_transcode_when_needed(self):
        source = self.tmp_path / "annotated.mp4"
        source.write_bytes(b"source")
        job_dir = self.tmp_path / "job"
        job_dir.mkdir()
        with patch("app.services.processing_service.shutil.which", return_value=None):
            with self.assertRaisesRegex(InferenceExecutionError, "FFmpeg is required"):
                _browser_compatible_video(source, job_dir)

        def write_transcoded_output(command, **_kwargs):
            Path(command[-1]).write_bytes(b"h264")
            return type("Completed", (), {"returncode": 0})()

        with patch(
            "app.services.processing_service.shutil.which",
            side_effect=lambda name: "ffmpeg.exe" if name == "ffmpeg" else None,
        ), patch(
            "app.services.processing_service.subprocess.run",
            side_effect=write_transcoded_output,
        ):
            converted = _browser_compatible_video(source, job_dir)
        self.assertEqual(converted.name, "annotated_browser_h264.mp4")
        self.assertEqual(converted.read_bytes(), b"h264")

        def compatible_probe(_command, **_kwargs):
            return type(
                "Probe",
                (),
                {
                    "returncode": 0,
                    "stdout": '{"streams":[{"codec_name":"h264","pix_fmt":"yuv420p"}]}',
                },
            )()

        with patch(
            "app.services.processing_service.shutil.which",
            side_effect=lambda name: "ffprobe.exe" if name == "ffprobe" else None,
        ), patch(
            "app.services.processing_service.subprocess.run",
            side_effect=compatible_probe,
        ):
            already_compatible = _browser_compatible_video(source, job_dir)
        self.assertEqual(already_compatible, source)

    def test_processing_job_rejects_artifacts_from_another_job_directory(self):
        other_job_dir = self.output_dir / "another-session"
        other_job_dir.mkdir(parents=True)
        result = {
            "summary": {"source_complete": True},
            "run_dir": str(other_job_dir),
            "events": [],
            "observations": [],
            "video_path": None,
        }
        db, session = self._run_fixed_result_job("job-artifact-isolation", result)
        self.assertEqual(session.status, "FAILED")
        self.assertIn("authorized job root", session.error_message)
        db.close()

if __name__ == "__main__":
    unittest.main()
