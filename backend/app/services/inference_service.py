from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import time
import sys
import threading
import uuid
from pathlib import Path
from typing import Any, Optional
from queue import Empty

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

    @property
    def initialization_error(self) -> Optional[str]:
        return None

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
    """Persistent isolated worker; protocol is JSON-only and diagnostics are drained."""

    is_mock = False
    mode_name = "real"

    def __init__(self, settings: Settings):
        from collections import deque
        from queue import Queue

        self.settings = settings
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen[str]] = None
        self._model_info_cache: Optional[dict[str, Any]] = None
        self._initialization_error: Optional[str] = None
        self._stdout_messages = Queue(maxsize=100)
        self._stderr_tail = deque(maxlen=100)
        self._stderr_lock = threading.Lock()
        self._stdout_thread: Optional[threading.Thread] = None
        self._stderr_thread: Optional[threading.Thread] = None

    def _worker_script_path(self) -> Path:
        return Path(__file__).resolve().parents[1] / "workers" / "inference_worker.py"

    def _python_executable(self) -> str:
        configured = self.settings.ai_python_executable
        if not configured:
            return sys.executable
        configured_path = Path(configured).expanduser()
        if not configured_path.is_absolute():
            configured_path = (PROJECT_ROOT / configured_path).resolve()
        if configured_path.is_file():
            return str(configured_path)
        resolved = shutil.which(configured)
        if resolved:
            return resolved
        raise InferenceUnavailableError("Configured AI_PYTHON_EXECUTABLE is unavailable.")

    def is_initialized(self) -> bool:
        return self._proc is not None and self._proc.poll() is None and self._model_info_cache is not None

    @property
    def initialization_error(self) -> Optional[str]:
        return self._initialization_error

    def active_device(self) -> Optional[str]:
        if self._model_info_cache:
            return self._model_info_cache.get("device") or self._model_info_cache.get("device_used")
        return None

    def _start_reader_threads(self, proc: subprocess.Popen[str]) -> None:
        from queue import Full

        def read_stdout() -> None:
            assert proc.stdout is not None
            for line in proc.stdout:
                try:
                    message = json.loads(line)
                except json.JSONDecodeError:
                    with self._stderr_lock:
                        self._stderr_tail.append(f"worker stdout (ignored): {line.rstrip()}")
                    continue
                try:
                    self._stdout_messages.put(message, timeout=0.1)
                except Full:
                    with self._stderr_lock:
                        self._stderr_tail.append("worker protocol queue is full")

        def read_stderr() -> None:
            assert proc.stderr is not None
            for line in proc.stderr:
                with self._stderr_lock:
                    self._stderr_tail.append(line.rstrip())

        self._stdout_thread = threading.Thread(target=read_stdout, name="exp04-stdout", daemon=True)
        self._stderr_thread = threading.Thread(target=read_stderr, name="exp04-stderr", daemon=True)
        self._stdout_thread.start()
        self._stderr_thread.start()

    def _await_message(self, timeout: float, stage: str) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise InferenceExecutionError(f"Inference worker {stage} timed out.")
            try:
                message = self._stdout_messages.get(timeout=min(remaining, 0.25))
                return message
            except Empty:
                pass
            if self._proc is not None and self._proc.poll() is not None:
                raise InferenceExecutionError(f"Inference worker exited during {stage}.")

    @staticmethod
    def _sha256(path: Path) -> str:
        import hashlib
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()

    def _verify_model_info(self, info: Any, package_dir: Path, model_path: Path) -> dict[str, Any]:
        if not isinstance(info, dict):
            raise InferenceExecutionError("EXP04 worker returned invalid model metadata.")
        def resolve_aliases(*keys: str) -> Any:
            values = [(key, info[key]) for key in keys if info.get(key) is not None]
            if not values:
                return None
            if any(value != values[0][1] for _, value in values[1:]):
                raise InferenceExecutionError(f"EXP04 metadata aliases disagree: {', '.join(key for key, _ in values)}.")
            return values[0][1]

        model_id = resolve_aliases("model_id", "model")
        version = resolve_aliases("model_version", "version")
        if model_id != EXP04_MODEL_SPEC["model_id"] or version != EXP04_MODEL_SPEC["model_version"]:
            raise InferenceExecutionError("EXP04 model identifier or version did not match the validated release.")
        model_sha = self._sha256(model_path)
        reported_model_sha = resolve_aliases("checkpoint_sha256", "model_sha256")
        if model_sha != EXP04_MODEL_SPEC["expected_model_sha256"] or (reported_model_sha and reported_model_sha != model_sha):
            raise InferenceExecutionError("EXP04 checkpoint SHA256 verification failed.")
        reported_config_sha = resolve_aliases("configuration_sha256", "config_sha256")
        # EXP04 calculates this digest over this precise frozen file.  Searching
        # the configs tree by hash could validate an unrelated file instead.
        config_file = package_dir / "configs" / "final_model_config_v1.0.0.json"
        verified_config = config_file.is_file() and self._sha256(config_file) == EXP04_MODEL_SPEC["expected_config_sha256"]
        if not verified_config or (reported_config_sha and reported_config_sha != EXP04_MODEL_SPEC["expected_config_sha256"]):
            raise InferenceExecutionError("EXP04 configuration SHA256 verification failed.")
        config_sha = EXP04_MODEL_SPEC["expected_config_sha256"]
        def normalize_mapping(mapping: Any) -> dict[int, Any]:
            if isinstance(mapping, list):
                return {i: name for i, name in enumerate(mapping)}
            if not isinstance(mapping, dict):
                raise InferenceExecutionError("EXP04 class mapping has an invalid type.")
            normalized_map: dict[int, Any] = {}
            for key, name in mapping.items():
                if isinstance(key, bool):
                    raise InferenceExecutionError("EXP04 class mapping contains a malformed class ID.")
                if isinstance(key, int):
                    class_id = key
                elif isinstance(key, str) and key.strip().isdigit():
                    class_id = int(key.strip())
                else:
                    raise InferenceExecutionError("EXP04 class mapping contains a malformed class ID.")
                if class_id in normalized_map:
                    raise InferenceExecutionError("EXP04 class mapping contains duplicate normalized class IDs.")
                normalized_map[class_id] = name
            return normalized_map

        mapping_aliases = [(key, normalize_mapping(info[key])) for key in ("class_names", "class_mapping", "classes", "names") if info.get(key) is not None]
        if not mapping_aliases:
            raise InferenceExecutionError("EXP04 worker did not report its class mapping.")
        normalized = mapping_aliases[0][1]
        if any(mapping != normalized for _, mapping in mapping_aliases[1:]):
            raise InferenceExecutionError("EXP04 class-mapping metadata aliases disagree.")
        if normalized != EXP04_MODEL_SPEC["class_mapping"]:
            raise InferenceExecutionError("EXP04 class mapping does not match the validated release.")
        # Identity checks (``is``) so 0/1 or "false" cannot satisfy a flag.
        if not (info.get("production_approved") is None or info.get("production_approved") is False):
            raise InferenceExecutionError("EXP04 metadata violates the prototype approval restriction.")
        if not (info.get("human_review_required") is None or info.get("human_review_required") is True):
            raise InferenceExecutionError("EXP04 metadata violates mandatory human review.")
        if any(not (info.get(flag) is None or info.get(flag) is False) for flag in ("automatic_alerts", "automatic_confirmation")):
            raise InferenceExecutionError("EXP04 metadata violates the prototype automation restrictions.")
        verified = dict(info)
        verified.update({"model_id": model_id, "model_version": version, "model_sha256": model_sha, "config_sha256": config_sha})
        return verified

    def _preinit_verify(self, package_dir: Path, model_path: Path) -> None:
        """Verify checkpoint and exact frozen configuration before any worker launch."""
        if not model_path.is_file() or self._sha256(model_path) != EXP04_MODEL_SPEC["expected_model_sha256"]:
            raise InferenceUnavailableError("EXP04 checkpoint SHA256 pre-initialization verification failed.")
        config_file = package_dir / "configs" / "final_model_config_v1.0.0.json"
        if not config_file.is_file() or self._sha256(config_file) != EXP04_MODEL_SPEC["expected_config_sha256"]:
            raise InferenceUnavailableError("EXP04 configuration SHA256 pre-initialization verification failed.")

    def _ensure_started(self, output_dir: Path) -> subprocess.Popen[str]:
        if self._proc is not None and self._proc.poll() is None:
            return self._proc
        pkg_dir = self.settings.resolved_path(self.settings.ai_package_dir)
        model_path = self.settings.resolved_path(self.settings.ai_model_path)
        if not self.settings.ai_inference_enabled:
            raise InferenceUnavailableError("Real AI inference is disabled (AI_INFERENCE_ENABLED=false).")
        if not (pkg_dir / "computer_vision" / "__init__.py").is_file():
            raise InferenceUnavailableError("Validated AI package is unavailable at configured AI_PACKAGE_DIR.")
        if not model_path.is_file():
            raise InferenceUnavailableError("Model checkpoint is unavailable at configured AI_MODEL_PATH.")
        try:
            self._preinit_verify(pkg_dir, model_path)
        except InferenceUnavailableError as exc:
            self._initialization_error = str(exc)
            raise
        output_dir.mkdir(parents=True, exist_ok=True)
        # This root belongs only to the persistent worker.  Individual pipeline
        # runs are copied into controlled application session directories only
        # after the worker has validated them.
        staging_dir = output_dir / ".exp04-worker-staging"
        staging_dir.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env["PYTHONPATH"] = str(pkg_dir)
        while True:
            try:
                self._stdout_messages.get_nowait()
            except Empty:
                break
        self._initialization_error = None
        proc = subprocess.Popen(
            [self._python_executable(), str(self._worker_script_path()), str(pkg_dir), self.settings.ai_device, str(staging_dir), str(model_path)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", env=env, cwd=str(PROJECT_ROOT), bufsize=1,
        )
        self._proc = proc
        self._start_reader_threads(proc)
        try:
            ready = self._await_message(self.settings.ai_worker_startup_timeout_seconds, "startup")
            if ready.get("type") != "ready":
                raise InferenceExecutionError("EXP04 worker initialization failed.")
            self._model_info_cache = self._verify_model_info(ready.get("model_info"), pkg_dir, model_path)
        except Exception as exc:
            self.shutdown()
            self._initialization_error = str(exc)
            raise
        return proc

    def process_video(self, *, video_path: Path, session_id: str, camera_id: Optional[str], source_video: str, processing_fps: float, save_video: bool, output_dir: Path) -> dict[str, Any]:
        if not video_path.is_file():
            raise InferenceExecutionError("Input video file is missing.")
        if not math.isfinite(processing_fps) or not math.isclose(
            processing_fps, 5.0, rel_tol=0.0, abs_tol=1e-9
        ):
            raise InferenceExecutionError("EXP04 processing_fps is fixed at 5.0.")
        with self._lock:
            proc = self._ensure_started(output_dir)
            assert proc.stdin is not None
            try:
                proc.stdin.write(json.dumps({"cmd": "process_video", "video_path": str(video_path), "session_id": session_id, "processing_fps": float(processing_fps), "save_video": bool(save_video)}) + "\n")
                proc.stdin.flush()
                response = self._await_message(self.settings.ai_worker_processing_timeout_seconds, "video processing")
            except InferenceExecutionError:
                self.shutdown()
                raise
            except Exception as exc:
                self.shutdown()
                raise InferenceExecutionError("Communication with inference worker failed.") from exc
            if not response.get("ok"):
                raise InferenceExecutionError(response.get("error") or "Inference failed.")
            result = response.get("result") or {}
            result["is_mock"] = False
            result["inference_mode"] = "real"
            result["device_used"] = self.active_device() or self.settings.ai_device
            result["pipeline_session_ids"] = result.get("pipeline_session_ids", [])
            return result

    def shutdown(self) -> None:
        proc = self._proc
        self._proc = None
        self._model_info_cache = None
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
        for pipe in (proc.stdin, proc.stdout, proc.stderr):
            if pipe is not None:
                try:
                    pipe.close()
                except Exception:
                    pass
        for reader in (self._stdout_thread, self._stderr_thread):
            if reader and reader.is_alive():
                reader.join(timeout=1)
        self._stdout_thread = None
        self._stderr_thread = None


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
        artifacts_available = self.settings.ai_inference_enabled and package_installed and checkpoint_available
        worker_ready = self.real_adapter.is_initialized()
        return {
            "package_installed": package_installed,
            "checkpoint_available": checkpoint_available,
            "artifacts_available": artifacts_available,
            "worker_initialized": worker_ready,
            "real_inference_available": artifacts_available and worker_ready,
            "package_dir": str(pkg_dir),
        }

    def get_model_info(self) -> ModelInfoResponse:
        readiness = self.check_filesystem_readiness()
        if readiness["real_inference_available"]:
            msg = "EXP04 worker initialized and release artifacts verified."
        elif readiness["artifacts_available"]:
            msg = ("EXP04 worker initialization failed verification: " + self.real_adapter.initialization_error) if self.real_adapter.initialization_error else "EXP04 files are present, but worker initialization has not yet been verified."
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
            package_dir_configured=self.settings.ai_package_dir.name,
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
        elif readiness["artifacts_available"]:
            status = "degraded"
            ready = False
            reason = (
                "EXP04 worker initialization failed verification: " + self.real_adapter.initialization_error
                if self.real_adapter.initialization_error
                else "EXP04 files are present; the worker has not completed a verified initialization handshake."
            )
        elif self.settings.ai_allow_mock_inference:
            status = "mock_only"
            ready = False
            reason = "Real AI inference is unavailable; explicit mock mode is permitted for testing."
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
        if not readiness["artifacts_available"]:
            health = self.get_model_health()
            raise InferenceUnavailableError(f"Real AI inference is unavailable: {health.reason}")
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
