from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import uuid
from pathlib import Path
from typing import Any, Optional

from app.config import PROJECT_ROOT, Settings, get_settings
from app.schemas.ai_monitoring import ModelHealthResponse, ModelInfoResponse, SafetyPolicySchema

EXP04_MODEL_SPEC = {
    "model_id": "EXP04",
    "model_version": "1.0.0",
    "architecture": "YOLO11n",
    "checkpoint_filename": "ppe_yolo11n_exp04_v1.0.0.pt",
    "inference_resolution": 960,
    "validated_processing_fps": 5.0,
    "expected_model_sha256": "1151a7a70dc658f19b4745d5b43fd6e7d3acf0878ef9385b8e43fda348de364d",
    "expected_config_sha256": "89c9ebbdcdd11d356b0fe278076cbf3c7a026071bd9a1693a956caeacc0a68b5",
    "class_mapping": {
        0: "helmet",
        1: "no-helmet",
        2: "no-vest",
        3: "person",
        4: "vest",
    },
    "frozen_thresholds": {
        "inference_resolution": 960.0,
        "min_inference_confidence": 0.001,
        "nms_iou": 0.70,
        "max_detections": 300.0,
        "helmet": 0.25,
        "no_helmet_candidate": 0.06,
        "no_helmet_high_confidence": 0.29,
        "no_vest_candidate": 0.13,
        "person": 0.25,
        "vest": 0.25,
    },
    "evaluation_metrics": {
        "precision": 0.7701,
        "recall": 0.7899,
        "map50": 0.7723,
        "map50_95": 0.3841,
        "evaluation_images": 90,
        "evaluation_annotations": 623,
        "t4_benchmark_fps": 7.94,
        "acceptance_criteria_passed": False,
    },
}


class InferenceUnavailableError(RuntimeError):
    """Raised when real AI inference is requested but unavailable."""


class InferenceExecutionError(RuntimeError):
    """Raised when an inference job fails during execution."""


class BaseInferenceAdapter:
    is_mock: bool = False
    mode_name: str = "real"

    def is_initialized(self) -> bool:
        return False

    def active_device(self) -> Optional[str]:
        return None

    def process_video(
        self,
        *,
        video_path: Path,
        session_id: str,
        camera_id: Optional[str],
        source_video: str,
        processing_fps: float,
        save_video: bool,
        output_dir: Path,
    ) -> dict[str, Any]:
        raise NotImplementedError

    def shutdown(self) -> None:
        return None


class PersistentWorkerInferenceAdapter(BaseInferenceAdapter):
    """Manages an isolated persistent Python subprocess running PPEPipeline."""

    is_mock = False
    mode_name = "real"

    def __init__(self, settings: Settings):
        self.settings = settings
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen[str]] = None
        self._model_info_cache: Optional[dict[str, Any]] = None

    def _worker_script_path(self) -> Path:
        return Path(__file__).resolve().parents[1] / "workers" / "inference_worker.py"

    def _python_executable(self) -> str:
        if self.settings.ai_python_executable:
            return self.settings.ai_python_executable
        return sys.executable

    def is_initialized(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def active_device(self) -> Optional[str]:
        if self._model_info_cache and isinstance(self._model_info_cache, dict):
            return self._model_info_cache.get("device")
        return None

    def _ensure_started(self, output_dir: Path) -> subprocess.Popen[str]:
        if self._proc is not None and self._proc.poll() is None:
            return self._proc

        pkg_dir = self.settings.resolved_path(self.settings.ai_package_dir)
        model_path = self.settings.resolved_path(self.settings.ai_model_path)

        if not self.settings.ai_inference_enabled:
            raise InferenceUnavailableError(
                "Real AI inference is disabled (AI_INFERENCE_ENABLED=false)."
            )
        if not (pkg_dir / "computer_vision" / "__init__.py").is_file():
            raise InferenceUnavailableError(
                f"Validated AI package not found at configured AI_PACKAGE_DIR ({pkg_dir})."
            )
        if not model_path.is_file():
            raise InferenceUnavailableError(
                f"Model checkpoint not found at configured AI_MODEL_PATH ({model_path})."
            )

        output_dir.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env["PYTHONPATH"] = str(pkg_dir)

        proc = subprocess.Popen(
            [
                self._python_executable(),
                str(self._worker_script_path()),
                str(pkg_dir),
                self.settings.ai_device,
                str(output_dir),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            env=env,
            cwd=str(PROJECT_ROOT),
        )

        if proc.stdout is None or proc.stdin is None:
            proc.kill()
            raise InferenceExecutionError("Failed to open worker stdio pipes.")

        startup_line = proc.stdout.readline()
        if not startup_line:
            stderr_output = proc.stderr.read() if proc.stderr else ""
            proc.kill()
            raise InferenceExecutionError(
                f"Inference worker exited during startup. {stderr_output.strip()}"
            )

        try:
            startup_msg = json.loads(startup_line)
        except json.JSONDecodeError as exc:
            proc.kill()
            raise InferenceExecutionError(
                f"Invalid startup response from inference worker: {startup_line!r}"
            ) from exc

        if startup_msg.get("type") != "ready":
            proc.kill()
            raise InferenceExecutionError(
                startup_msg.get("error") or "Inference worker failed to initialize."
            )

        self._proc = proc
        self._model_info_cache = startup_msg.get("model_info")
        return proc

    def process_video(
        self,
        *,
        video_path: Path,
        session_id: str,
        camera_id: Optional[str],
        source_video: str,
        processing_fps: float,
        save_video: bool,
        output_dir: Path,
    ) -> dict[str, Any]:
        if not video_path.is_file():
            raise InferenceExecutionError(f"Input video file is missing: {video_path.name}")

        with self._lock:
            proc = self._ensure_started(output_dir)
            assert proc.stdin is not None and proc.stdout is not None
            request = {
                "cmd": "process_video",
                "video_path": str(video_path),
                "processing_fps": float(processing_fps),
                "save_video": bool(save_video),
            }
            try:
                proc.stdin.write(json.dumps(request) + "\n")
                proc.stdin.flush()
                response_line = proc.stdout.readline()
            except Exception as exc:
                self.shutdown()
                raise InferenceExecutionError(
                    f"Communication error with inference worker: {exc}"
                ) from exc

            if not response_line:
                stderr_tail = proc.stderr.read() if proc.stderr else ""
                self.shutdown()
                raise InferenceExecutionError(
                    f"Inference worker terminated unexpectedly. {stderr_tail.strip()}"
                )

            try:
                payload = json.loads(response_line)
            except json.JSONDecodeError as exc:
                self.shutdown()
                raise InferenceExecutionError(
                    f"Malformed response from inference worker: {response_line!r}"
                ) from exc

            if not payload.get("ok"):
                raise InferenceExecutionError(
                    payload.get("error") or "Unknown inference error."
                )

            raw_result = payload["result"]
            raw_result["is_mock"] = False
            raw_result["inference_mode"] = "real"
            raw_result["device_used"] = self.active_device() or self.settings.ai_device
            return raw_result

    def shutdown(self) -> None:
        proc = self._proc
        if proc is None:
            return
        try:
            if proc.poll() is None and proc.stdin is not None:
                proc.stdin.write(json.dumps({"cmd": "shutdown"}) + "\n")
                proc.stdin.flush()
                proc.wait(timeout=3)
        except Exception:
            try:
                proc.kill()
                proc.wait(timeout=2)
            except Exception:
                pass
        finally:
            for pipe in (proc.stdin, proc.stdout, proc.stderr):
                if pipe is not None:
                    try:
                        pipe.close()
                    except Exception:
                        pass
            self._proc = None


class MockInferenceAdapter(BaseInferenceAdapter):
    """Explicitly labeled mock inference adapter for backend integration testing."""

    is_mock = True
    mode_name = "mock"

    def is_initialized(self) -> bool:
        return True

    def active_device(self) -> Optional[str]:
        return "mock-cpu"

    def process_video(
        self,
        *,
        video_path: Path,
        session_id: str,
        camera_id: Optional[str],
        source_video: str,
        processing_fps: float,
        save_video: bool,
        output_dir: Path,
    ) -> dict[str, Any]:
        if not video_path.is_file():
            raise InferenceExecutionError("Input video file does not exist.")

        job_run_dir = output_dir / session_id
        job_run_dir.mkdir(parents=True, exist_ok=True)

        # Preserve video format safely for mock review playback if requested
        annotated_path: Optional[Path] = None
        if save_video:
            annotated_path = job_run_dir / f"mock_annotated{video_path.suffix}"
            annotated_path.write_bytes(video_path.read_bytes())

        incident_id = f"mock-inc-{uuid.uuid4().hex[:12]}"
        open_event_id = f"mock-evt-open-{uuid.uuid4().hex[:12]}"
        close_event_id = f"mock-evt-close-{uuid.uuid4().hex[:12]}"

        opened_event = {
            "schema_version": "1.0.0",
            "event_id": open_event_id,
            "event_type": "INCIDENT_OPENED",
            "timestamp_seconds": 1.2,
            "synthetic": True,
            "test_only": True,
            "incident": {
                "incident_id": incident_id,
                "session_id": session_id,
                "source_video": source_video,
                "camera_id": camera_id,
                "model_id": EXP04_MODEL_SPEC["model_id"],
                "model_version": EXP04_MODEL_SPEC["model_version"],
                "track_id": 1,
                "equipment": "helmet",
                "violation_type": "no-helmet",
                "status": "OPEN",
                "review_status": "PENDING_REVIEW",
                "opened_at_seconds": 1.2,
                "closed_at_seconds": None,
                "duration_seconds": None,
                "negative_observations": 2,
                "peak_negative_ratio": 0.667,
                "human_review_required": True,
                "confirmed_violation": False,
            },
            "human_review_required": True,
            "automatic_alerts": False,
        }

        closed_event = {
            "schema_version": "1.0.0",
            "event_id": close_event_id,
            "event_type": "INCIDENT_CLOSED",
            "timestamp_seconds": 3.4,
            "synthetic": True,
            "test_only": True,
            "incident": {
                "incident_id": incident_id,
                "session_id": session_id,
                "source_video": source_video,
                "camera_id": camera_id,
                "model_id": EXP04_MODEL_SPEC["model_id"],
                "model_version": EXP04_MODEL_SPEC["model_version"],
                "track_id": 1,
                "equipment": "helmet",
                "violation_type": "no-helmet",
                "status": "CLOSED",
                "review_status": "PENDING_REVIEW",
                "opened_at_seconds": 1.2,
                "closed_at_seconds": 3.4,
                "duration_seconds": 2.2,
                "closure_reason": "END_OF_MOCK_CLIP",
                "negative_observations": 4,
                "peak_negative_ratio": 0.727,
                "human_review_required": True,
                "confirmed_violation": False,
            },
            "human_review_required": True,
            "automatic_alerts": False,
        }

        observations = [
            {
                "frame_index": 0,
                "timestamp_seconds": 0.0,
                "worker_track_id": 1,
                "worker_state": "UNKNOWN",
                "helmet_state": "UNKNOWN",
                "vest_state": "PRESENT",
                "person_confidence": None,
                "helmet_confidence": None,
                "vest_confidence": None,
            },
            {
                "frame_index": 6,
                "timestamp_seconds": 1.2,
                "worker_track_id": 1,
                "worker_state": "SUSPECTED_VIOLATION",
                "helmet_state": "SUSPECTED_ABSENT",
                "vest_state": "PRESENT",
                "person_confidence": None,
                "helmet_confidence": None,
                "vest_confidence": None,
            },
            {
                "frame_index": 6,
                "timestamp_seconds": 1.2,
                "worker_track_id": 2,
                "worker_state": "COMPLIANT",
                "helmet_state": "PRESENT",
                "vest_state": "PRESENT",
                "person_confidence": None,
                "helmet_confidence": None,
                "vest_confidence": None,
            },
        ]

        summary = {
            "is_mock": True,
            "inference_mode": "mock",
            "source_video": source_video,
            "processing_fps": processing_fps,
            "processed_frames": 18,
            "worker_observations": 3,
            "track_ids": [1, 2],
            "compliant_observations": 1,
            "unknown_observations": 1,
            "suspected_violation_observations": 1,
            "suspected_incidents_count": 1,
            "confirmed_violations_count": 0,
            "throughput_fps": processing_fps,
            "model_id": EXP04_MODEL_SPEC["model_id"],
            "model_version": EXP04_MODEL_SPEC["model_version"],
            "note": "Explicit mock adapter output for integration testing; not real YOLO inference.",
        }

        return {
            "is_mock": True,
            "inference_mode": "mock",
            "device_used": "mock-cpu",
            "summary": summary,
            "run_dir": str(job_run_dir),
            "video_path": str(annotated_path) if annotated_path else None,
            "latency_summary": {"records_count": 0},
            "incidents": [closed_event["incident"]],
            "events": [opened_event, closed_event],
            "observations": observations,
        }


class InferenceService:
    """Facade coordinating model readiness reporting and adapter selection."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        real_adapter: Optional[BaseInferenceAdapter] = None,
        mock_adapter: Optional[BaseInferenceAdapter] = None,
    ):
        self.settings = settings or get_settings()
        self.real_adapter = real_adapter or PersistentWorkerInferenceAdapter(self.settings)
        self.mock_adapter = mock_adapter or MockInferenceAdapter()

    def check_filesystem_readiness(self) -> dict[str, bool]:
        pkg_dir = self.settings.resolved_path(self.settings.ai_package_dir)
        model_path = self.settings.resolved_path(self.settings.ai_model_path)
        package_installed = (
            (pkg_dir / "computer_vision" / "__init__.py").is_file()
            and (pkg_dir / "computer_vision" / "pipeline.py").is_file()
        )
        checkpoint_available = model_path.is_file()
        real_available = (
            self.settings.ai_inference_enabled
            and package_installed
            and checkpoint_available
        )
        return {
            "package_installed": package_installed,
            "checkpoint_available": checkpoint_available,
            "real_inference_available": real_available,
            "package_dir": str(pkg_dir),
        }

    def get_model_info(self) -> ModelInfoResponse:
        readiness = self.check_filesystem_readiness()
        if readiness["real_inference_available"]:
            msg = "EXP04 package and checkpoint detected; real inference is enabled."
        elif not readiness["package_installed"]:
            msg = (
                "AI package computer_vision_v1.0.0 is not installed at AI_PACKAGE_DIR. "
                "Real inference is unavailable."
            )
        elif not readiness["checkpoint_available"]:
            msg = (
                "AI package detected, but checkpoint ppe_yolo11n_exp04_v1.0.0.pt is missing "
                "at AI_MODEL_PATH. Real inference is unavailable."
            )
        else:
            msg = (
                "AI package and checkpoint found, but AI_INFERENCE_ENABLED is false."
            )

        return ModelInfoResponse(
            model_id=EXP04_MODEL_SPEC["model_id"],
            model_version=EXP04_MODEL_SPEC["model_version"],
            architecture=EXP04_MODEL_SPEC["architecture"],
            package_installed=readiness["package_installed"],
            checkpoint_available=readiness["checkpoint_available"],
            inference_enabled=self.settings.ai_inference_enabled,
            real_inference_available=readiness["real_inference_available"],
            mock_inference_allowed=self.settings.ai_allow_mock_inference,
            device_configured=self.settings.ai_device,
            device_active=self.real_adapter.active_device(),
            processing_fps=self.settings.ai_processing_fps,
            inference_resolution=EXP04_MODEL_SPEC["inference_resolution"],
            expected_model_sha256=EXP04_MODEL_SPEC["expected_model_sha256"],
            expected_config_sha256=EXP04_MODEL_SPEC["expected_config_sha256"],
            class_mapping=EXP04_MODEL_SPEC["class_mapping"],
            frozen_thresholds=EXP04_MODEL_SPEC["frozen_thresholds"],
            evaluation_metrics=EXP04_MODEL_SPEC["evaluation_metrics"],
            safety_policy=SafetyPolicySchema(**self.settings.safety_policy),
            package_dir_configured=str(self.settings.ai_package_dir),
            status_message=msg,
        )

    def get_model_health(self) -> ModelHealthResponse:
        readiness = self.check_filesystem_readiness()
        worker_init = self.real_adapter.is_initialized()

        if readiness["real_inference_available"]:
            status = "ready"
            ready = True
            reason = (
                "Real inference ready (worker initialized)."
                if worker_init
                else "Real inference configured and artifacts verified; worker initializes on first job."
            )
        elif self.settings.ai_allow_mock_inference:
            status = "mock_only"
            ready = False
            reason = (
                "Real AI inference is unavailable; explicit mock mode is permitted for testing."
            )
        else:
            status = "unavailable"
            ready = False
            if not readiness["package_installed"]:
                reason = "AI package computer_vision_v1.0.0 is not installed."
            elif not readiness["checkpoint_available"]:
                reason = "Model checkpoint ppe_yolo11n_exp04_v1.0.0.pt is missing."
            else:
                reason = "Real AI inference is disabled by configuration (AI_INFERENCE_ENABLED=false)."

        return ModelHealthResponse(
            ready=ready,
            status=status,
            package_installed=readiness["package_installed"],
            checkpoint_available=readiness["checkpoint_available"],
            inference_enabled=self.settings.ai_inference_enabled,
            worker_initialized=worker_init,
            real_inference_available=readiness["real_inference_available"],
            mock_inference_allowed=self.settings.ai_allow_mock_inference,
            device_active=self.real_adapter.active_device(),
            reason=reason,
            safety_policy=SafetyPolicySchema(**self.settings.safety_policy),
        )

    def resolve_adapter(self, requested_mode: str = "auto") -> BaseInferenceAdapter:
        """Select adapter strictly without silent fallback to mock inference."""
        mode = (requested_mode or "auto").lower()
        if mode not in {"auto", "real", "mock"}:
            raise ValueError(f"Unsupported inference_mode: {requested_mode!r}")

        readiness = self.check_filesystem_readiness()

        if mode == "mock":
            if not self.settings.ai_allow_mock_inference:
                raise InferenceUnavailableError(
                    "Mock inference is disabled (AI_ALLOW_MOCK_INFERENCE=false)."
                )
            return self.mock_adapter

        # Both 'real' and 'auto' require real inference; never silently substitute mock.
        if not readiness["real_inference_available"]:
            health = self.get_model_health()
            raise InferenceUnavailableError(
                f"Real AI inference is unavailable: {health.reason}"
            )
        return self.real_adapter

    def shutdown(self) -> None:
        self.real_adapter.shutdown()


_inference_service: Optional[InferenceService] = None


def get_inference_service() -> InferenceService:
    global _inference_service
    if _inference_service is None:
        _inference_service = InferenceService(get_settings())
    return _inference_service


def reset_inference_service(service: Optional[InferenceService] = None) -> None:
    global _inference_service
    if _inference_service is not None and _inference_service is not service:
        _inference_service.shutdown()
    _inference_service = service
