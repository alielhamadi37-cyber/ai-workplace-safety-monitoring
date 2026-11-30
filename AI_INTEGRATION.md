# AI Integration Contract — `computer_vision_v1.0.0` (EXP04)

This document defines the technical integration contract between the FastAPI/PostgreSQL/React application and Person 1's validated `computer_vision_v1.0.0` package (`EXP04`).

---

## 1. Model Specifications & Frozen Parameters

| Property | Value |
|---|---|
| Model identifier | `EXP04` |
| Architecture | `YOLO11n` |
| Model version | `1.0.0` |
| Checkpoint filename | `ppe_yolo11n_exp04_v1.0.0.pt` |
| Inference resolution | `960` |
| Validated processing frequency | `5 FPS` |
| Approximate checkpoint size | `5.31 MiB` |
| Model SHA256 | `1151a7a70dc658f19b4745d5b43fd6e7d3acf0878ef9385b8e43fda348de364d` |
| Configuration SHA256 | `89c9ebbdcdd11d356b0fe278076cbf3c7a026071bd9a1693a956caeacc0a68b5` |

### Exact Class Mapping

| Class ID | Class Name |
|---|---|
| `0` | `helmet` |
| `1` | `no-helmet` |
| `2` | `no-vest` |
| `3` | `person` |
| `4` | `vest` |

### Frozen Thresholds (Do Not Override)

- `inference_resolution`: `960`
- `min_inference_confidence`: `0.001`
- `nms_iou`: `0.70`
- `max_detections`: `300`
- `helmet`: `0.25`
- `no_helmet_candidate`: `0.06`
- `no_helmet_high_confidence`: `0.29`
- `no_vest_candidate`: `0.13`
- `person`: `0.25`
- `vest`: `0.25`

Never override these per-class thresholds with a global `0.5` threshold.

---

## 2. Mandatory Safety & Scientific Prototype Restrictions

Independent test-set performance (90 images, 623 annotations):
- Precision: `0.7701`
- Recall: `0.7899`
- mAP50: `0.7723`
- mAP50-95: `0.3841`
- Three predefined independent operating-point acceptance criteria: **not satisfied**.

Therefore, the backend and frontend strictly enforce:
- `production_approved = false`
- `human_review_required = true`
- `automatic_alerts = false`
- `automatic_confirmation = false`

External notification channels (Telegram, email, webhooks) are disabled, and closing an incident lifecycle (`INCIDENT_CLOSED`) never sets `confirmed_violation = true`.

---

## 3. Package Isolation & Adapter Architecture

The repository contains a legacy `computer_vision/` directory at the root. To prevent Python import-name collisions without modifying Person 1's internal package structure:

1. Extract `computer_vision_v1.0.0/` into:
   ```text
   ai/computer_vision_v1.0.0/
   ```
2. `backend/app/services/inference_service.py` launches `backend/app/workers/inference_worker.py` as a **persistent isolated subprocess** (using `AI_PYTHON_EXECUTABLE` if configured, or `sys.executable`) with `PYTHONPATH` restricted to `AI_PACKAGE_DIR` and repository root removed from `sys.path`.
3. `PPEPipeline` is loaded **once** per worker lifecycle and kept resident across jobs, protected by a serialization lock so concurrent HTTP requests do not corrupt tracking state or overload GPU memory.
4. `Path` objects and `pandas.DataFrame` (`latency_df`) outputs are converted into JSON-safe structures inside the worker before returning to FastAPI.
5. Mock inference (`MockInferenceAdapter`) is strictly opt-in (`AI_ALLOW_MOCK_INFERENCE=true` + `inference_mode=mock`). Requests for `real` or `auto` return HTTP `503` when the AI package or checkpoint is absent—never silently falling back to mock.

### Expected Public Interface (`computer_vision_v1.0.0`)

```python
from computer_vision import PPEPipeline

pipeline = PPEPipeline(
    package_root="/path/to/computer_vision_v1.0.0",
    device="auto",
    output_dir="/path/to/runs",
)

result = pipeline.process_video(
    video_path="/path/to/input.mp4",
    processing_fps=5.0,
    save_video=True,
)
```

Expected keys in `result`: `summary`, `run_dir`, `video_path`, `latency_df`, `incidents`, `events` (and optional `observations` for paginated frame persistence).

---

## 4. API & Processing Job Contract

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/model/info` | Model metadata, SHA256 hashes, frozen thresholds, safety policy |
| `GET` | `/model/health` | Real inference readiness (`ready`, `unavailable`, `mock_only`) |
| `POST` | `/processing/jobs` | Multipart video upload (`file`, `camera_id`, `processing_fps`, `save_video`, `inference_mode`) |
| `GET` | `/processing/jobs` | List processing jobs (`status`, `camera_id`, pagination) |
| `GET` | `/processing/jobs/{job_id}` | Job status (`PENDING`, `RUNNING`, `COMPLETED`, `FAILED`) & safe artifact URLs |
| `GET` | `/processing/jobs/{job_id}/summary` | Summary statistics and safety policy |
| `GET` | `/processing/jobs/{job_id}/video` | Controlled download/stream of annotated video (`409` if not completed) |
| `GET` | `/processing/jobs/{job_id}/events` | Lifecycle events recorded for the job's session |
| `GET` | `/processing/jobs/{job_id}/incidents` | Suspected incidents recorded for the job's session |
| `GET` | `/processing/jobs/{job_id}/frames` | Paginated `FrameObservation` rows (`worker_state`, `track_id`, `skip`, `limit`) |
| `POST` | `/events/incidents` | Idempotent ingestion of `INCIDENT_OPENED` / `INCIDENT_CLOSED` |
| `GET` | `/events/incidents` | List lifecycle events (`include_synthetic=false` by default) |
| `GET` | `/suspected-incidents` | List suspected incidents for human review |
| `GET` | `/suspected-incidents/{incident_id}` | Inspect suspected incident details |
| `POST` | `/suspected-incidents/{incident_id}/review` | Submit explicit human review decision (`CONFIRMED_VIOLATION`, `DISMISSED`, `INCONCLUSIVE`) |

Legacy endpoints (`/incidents/`, `/incidents/stats`, `DELETE /incidents/{incident_id}`, `GET /health`) remain fully operational.

---

## 5. Incident Lifecycle Event Contract & Semantic Rules

- **Supported event types**: `INCIDENT_OPENED`, `INCIDENT_CLOSED`
- **Idempotency**: `event_id` is the primary key in `incident_lifecycle_events`. Duplicate `event_id` submissions return `status: "duplicate"` without creating extra rows.
- **Incident association**: `incident_id` links opening and closing events to **one** row in `suspected_incidents`. Opening + closing never count as two incidents.
- **Session isolation**: `worker_track_id` is local to `session_id`. Cross-session `incident_id` updates return `409 Conflict`. Unknown `incident_id` on `INCIDENT_CLOSED` returns `404 Not Found`.
- **Violation mapping**: `no-helmet` → `NO_HELMET`, `no-vest` → `NO_VEST` (raw value preserved in `raw_violation_type`).
- **Timestamps & ratios**: `opened_at_seconds` / `closed_at_seconds` / `timestamp_seconds` are video-relative seconds (distinct from wall-clock `created_at` / `ingested_at`). `peak_negative_ratio` is a temporal evidence ratio, **not** YOLO detection confidence.
- **Worker & equipment states**:
  - Worker: `COMPLIANT`, `UNKNOWN`, `SUSPECTED_VIOLATION`
  - Equipment: `PRESENT`, `UNKNOWN`, `SUSPECTED_ABSENT`
  - `UNKNOWN` is never treated as `COMPLIANT` and never treated as proof of a violation.

---

## 6. Future Multi-Agent & Orchestration Contracts

- **Human review workflow**: Consumers poll `GET /suspected-incidents?review_status=PENDING_REVIEW&include_synthetic=false` and submit decisions via `POST /suspected-incidents/{incident_id}/review`.
- **n8n / Reporting / MLOps**: Read-only queries against `/processing/jobs/{job_id}/summary`, `/suspected-incidents`, and `/events/incidents`.
- **Synthetic test isolation**: Events with `synthetic: true` or `test_only: true` are tagged `is_synthetic=true` and `routed_to: "synthetic_test_workflow"`, excluded from default `/events/incidents` queries unless `include_synthetic=true`.

---

## 7. Step-by-Step Installation Instructions for Person 1

1. Extract the validated `computer_vision_v1.0.0` ZIP directly into `ai/computer_vision_v1.0.0/` so `ai/computer_vision_v1.0.0/computer_vision/pipeline.py` and `ai/computer_vision_v1.0.0/models/ppe_yolo11n_exp04_v1.0.0.pt` exist.
2. Create an isolated AI virtual environment (Python 3.13.16 recommended) and install `torch`/`torchvision` + `requirements-ai.txt`:
   ```powershell
   python -m venv .venv-ai
   .venv-ai\Scripts\Activate.ps1
   # Choose GPU (CUDA 13.0) or CPU PyTorch build:
   pip install torch==2.14.1+cu130 torchvision==0.29.1+cu130 --index-url https://download.pytorch.org/whl/cu130
   pip install -r requirements-ai.txt
   pip check
   ```
3. Rerun the original 49 AI package pytest tests inside `ai/computer_vision_v1.0.0/` without modifying assertions:
   ```powershell
   pytest ai/computer_vision_v1.0.0/tests
   ```
4. Configure `.env` (never commit `.env`):
   ```env
   AI_PACKAGE_DIR=./ai/computer_vision_v1.0.0
   AI_MODEL_PATH=./ai/computer_vision_v1.0.0/models/ppe_yolo11n_exp04_v1.0.0.pt
   AI_PYTHON_EXECUTABLE=./.venv-ai/Scripts/python.exe
   AI_INFERENCE_ENABLED=true
   AI_ALLOW_MOCK_INFERENCE=false
   ```
5. Verify `/model/health` returns `"status": "ready"` and test uploading `test_videos/chantier.mp4` through **Processed-video mode** in the frontend or `POST /processing/jobs`.
