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
2. `backend/app/services/inference_service.py` launches `backend/app/workers/inference_worker.py` as a **persistent isolated subprocess** (using `AI_PYTHON_EXECUTABLE` if configured, or `sys.executable`) with `PYTHONPATH` restricted to `AI_PACKAGE_DIR` and repository root removed from `sys.path`. The worker reserves stdout for newline-delimited protocol JSON, redirects Python stdout diagnostics to stderr, drains stderr continuously, and enforces bounded startup and processing timeouts.
3. `PPEPipeline` is loaded **once** per worker lifecycle and kept resident across jobs, protected by a serialization lock so concurrent HTTP requests do not corrupt tracking state or overload GPU memory.
4. `Path` objects and `pandas.DataFrame` (`latency_df`) outputs are converted into JSON-safe structures inside the worker before returning to FastAPI. The application session ID is applied to persisted events, incidents, and frame observations; original pipeline event payloads and pipeline session IDs remain stored for traceability.
5. Mock inference (`MockInferenceAdapter`) is strictly opt-in (`AI_ALLOW_MOCK_INFERENCE=true` + `inference_mode=mock`). Requests for `real` or `auto` return HTTP `503` when the AI package or checkpoint is absent—never silently falling back to mock.

### Expected Public Interface (`computer_vision_v1.0.0`)

```python
from computer_vision import PPEPipeline

pipeline = PPEPipeline(
    package_root="/path/to/computer_vision_v1.0.0",
    model_path="/path/to/ppe_yolo11n_exp04_v1.0.0.pt",
    device="auto",
    output_dir="/path/to/runs",
)

result = pipeline.process_video(
    video_path="/path/to/input.mp4",
    processing_fps=5.0,
    save_video=True,
)
```

The validated `result` contains exactly: `summary`, `run_dir`, `video_path`, `latency_df`, `incidents`, and `events`. It does not contain `observations`. The adapter reads `run_dir/frame_records.json` and persists one database frame observation per worker record. Real EXP04 workers use `temporal_helmet.state`, `temporal_vest.state`, and `temporal_overall_state`; these nested temporal decisions take precedence over legacy aliases and raw spatial association states. `UNKNOWN` remains `UNKNOWN`, and absent confidence values remain null. A missing or malformed frame-record file fails the job rather than returning an empty success.

`PPEPipeline.output_dir` is read-only and its video processor captures that root during initialization. The persistent worker therefore writes first to a dedicated `.exp04-worker-staging` root, validates that each returned run is newly created beneath it and matches the pipeline session ID, then copies that exact run into the requesting application session directory. Application code only consumes the published run; it does not authorize the staging root for artifact delivery.

The pipeline summary uses `temporal_state_distribution` and `raw_state_distribution` dictionaries keyed by `COMPLIANT`, `UNKNOWN`, and `SUSPECTED_VIOLATION`. The frontend consumes those distributions; a missing count is shown as zero only when its corresponding distribution exists. Real inference requires the summary's `source_complete` field, and incomplete decoding is stored as a failed job with `source_completion_status=INCOMPLETE`.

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
2. Create an isolated AI virtual environment with the validated Python 3.13.16 runtime, then install exactly one PyTorch build followed by the pinned AI requirements:
   ```powershell
   py -3.13 -m venv .venv-ai
   .venv-ai\Scripts\Activate.ps1
   # CPU:
   python -m pip install torch==2.14.1+cpu torchvision==0.29.1+cpu --index-url https://download.pytorch.org/whl/cpu
   # OR GPU (CUDA 13.0; requires compatible NVIDIA driver/runtime):
   python -m pip install torch==2.14.1+cu130 torchvision==0.29.1+cu130 --index-url https://download.pytorch.org/whl/cu130
   # Install the remaining pinned dependencies (includes opencv-python 4.14.0.94):
   python -m pip install -r requirements-ai.txt
   python -m pip check
   ```
   `opencv-python` is the pip distribution name and its pinned wheel version is `4.14.0.94`; `cv2.__version__` reports the OpenCV library version (`4.14.0`), not the wheel version. Do not install `opencv-python-headless` or another OpenCV distribution into the same environment.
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
   AI_PROCESSING_FPS=5
   AI_WORKER_STARTUP_TIMEOUT_SECONDS=120
   AI_WORKER_PROCESSING_TIMEOUT_SECONDS=3600
   ```
5. Install FFmpeg and make `ffmpeg` (and preferably `ffprobe`) available on `PATH`. Real annotated output is inspected for browser-compatible H.264/yuv420p; other codecs are transcoded to H.264 MP4. A failed or unavailable required transcode fails the job instead of silently publishing an incompatible video.
6. Verify `/model/health` returns `"status": "ready"` only after the worker initialization handshake and `model_info()` verification succeed. Submit `test_videos/chantier.mp4` through **Processed-video mode** or `POST /processing/jobs` at exactly `5 FPS`.

### Docker runtime

The backend image uses `/usr/local/bin/python` (also resolved by the Compose default `AI_PYTHON_EXECUTABLE=python`) unless `AI_PYTHON_EXECUTABLE` is configured explicitly. The isolated AI interpreter must have the selected CPU/GPU PyTorch build and `requirements-ai.txt` installed; setting the variable to a missing executable makes real inference unavailable. For a separate interpreter in a custom image, set it to its absolute container path, for example `/opt/ai-venv/bin/python`. The package mount remains read-only. Docker GPU passthrough and a GPU-enabled image must be configured by the deployment operator; this repository does not claim that GPU inference has been exercised.

### Version-control and redistribution strategy

`.gitignore` uses a deny-by-default rule for `ai/computer_vision_v1.0.0/`. It allows only reviewed Python source/tests, selected configuration formats (`.yaml`, `.yml`, `.json`), and named documentation files. Model weights (`.pt`, `.pth`, `.onnx`, `.engine`), datasets, local runs, uploads, generated evidence, and incident artifacts remain excluded. Do not use `git add -f` to bypass these rules. Before adding any Person 1 source, configuration, or documentation, confirm that it is authorized for this repository; keep checkpoints, datasets, and private evidence out unless redistribution rights are explicitly confirmed.

### PostgreSQL migration regression

The PostgreSQL test uses `TEST_POSTGRES_ADMIN_URL` only to create and drop a uniquely named disposable database. Use an isolated PostgreSQL 16 instance and a role with `CREATEDB`:

```powershell
docker run --rm --detach --name exp04-pg-test `
  -e POSTGRES_USER=exp04_test_user `
  -e POSTGRES_PASSWORD=exp04_test_password `
  -e POSTGRES_DB=postgres `
  -p 127.0.0.1:55439:5432 postgres:16
$env:TEST_POSTGRES_ADMIN_URL = "postgresql+psycopg://exp04_test_user:exp04_test_password@127.0.0.1:55439/postgres"
.\.venv\Scripts\python.exe -m unittest backend.tests.test_postgres_migrations -v
Remove-Item Env:\TEST_POSTGRES_ADMIN_URL
docker stop exp04-pg-test
```

The test covers migration upgrade/downgrade and preservation of legacy incident rows, real-format opening/closing events, duplicate ingestion, session remapping, and transaction rollback after a partial ingestion.

### Worker staging lifecycle and artifact publication (AI-INT-01.1)

1. `InferenceService._ensure_started` creates `<output_dir>/.exp04-worker-staging` and passes it to the worker as the immutable `PPEPipeline(output_dir=...)`. The pipeline's `output_dir` is never reassigned or patched.
2. Before each `process_video`, the worker snapshots the existing directories in the staging root. After the call, the returned `run_dir` must (a) resolve inside the staging root, (b) be absent from the snapshot (a new run), and (c) have a directory name equal to the returned `summary.session_id`.
   The run's parent must be the staging root or `<staging>/<video_stem>`, and every path component below the staging root is checked for symbolic links, Windows junctions and reparse points before resolution.
3. Application session identifiers are validated (`[A-Za-z0-9][A-Za-z0-9_-]{0,127}`, never the staging name), and the staging root and `<output_dir>/<application_session_id>` must not overlap.
4. Before publication: the whole run tree must contain only regular files and plain directories (no links/reparse points); the annotated video must be a regular file inside the run with a supported video extension (mandatory when `save_video=true`); `evidence_index.json`, if present, must be a regular file. Absolute evidence references into the run are rewritten as run-relative paths; relative references are preserved; absolute references outside the run are left for the processing service to reject.
5. Publication (`publish_run`): the run is moved into a temporary sibling `<session>/.publishing-<pipeline_session_id>-<random>`, re-validated, then renamed to `<output_dir>/<application_session_id>/<pipeline_session_id>`. Existing targets are never overwritten. On any failure only that temporary directory is removed.
6. Same-volume publication uses a rename (`os.replace`), so large annotated videos are not copied. On a different volume it falls back to `shutil.copytree(symlinks=True)` followed by removal of the exact staging run; the copy fallback is not atomic (if it fails midway, the temporary directory is removed and the staging run remains).
7. Staging cleanup (`remove_staging_run`): deletes exactly one worker-owned staging run and its per-video parent only if that parent is now empty. It refuses the staging root itself, anything outside it, and linked paths. If reading `frame_records.json` from the published run fails, the published run is removed.
8. `video_path` is remapped to the published run; `evidence_index.json` is read before the move from the validated run.

### Integrity verification

- **Pre-initialization (backend `_preinit_verify`, before any worker process is created):** the checkpoint SHA-256 must equal `1151a7a7…de364d` and the exact file `configs/final_model_config_v1.0.0.json` must hash to `89c9ebbd…0a68b5`. On failure the worker is never launched, `initialization_error` is set and `InferenceUnavailableError` is raised.
- **Pre-initialization (EXP04 configuration loader, unmodified):** verifies the checkpoint SHA-256 against the model configuration, computes the configuration SHA-256, and requires `reports/final_evaluation_summary.json`, whose `checkpoint_sha256` and `configuration_sha256` must match and whose `acceptance` block is read. **Deployments must ship this evaluation report**; without it the pipeline cannot initialize.
- **Post-initialization (backend `_verify_model_info`):** recomputes the model SHA-256 (`1151a7a7…de364d`) and checks the exact file `configs/final_model_config_v1.0.0.json` against `89c9ebbd…0a68b5`. Reported aliases (`checkpoint_sha256`/`model_sha256`, `configuration_sha256`/`config_sha256`, and `class_names`/`class_mapping`/`classes`/`names`) must agree with each other and with the frozen values. Class IDs must be integers or digit strings (no text, floats or booleans), duplicate normalized IDs are rejected, and governance flags must be the exact booleans (look-alikes such as `1`, `0` or `"false"` are rejected). Any governance flag other than `production_approved=false`, `human_review_required=true`, `automatic_alerts=false`, `automatic_confirmation=false` rejects the worker.

### EXP04 metadata and temporal equipment-state contract

Frame records carry nested `temporal_helmet` / `temporal_vest` objects (`{"state": ...}`), which take precedence over the legacy aliases `temporal_helmet_state` / `helmet_temporal_state` (and vest equivalents). Equipment states normalize to `PRESENT`, `SUSPECTED_ABSENT` or `UNKNOWN`; worker state is taken from `temporal_overall_state`. `UNKNOWN` is never treated as compliance or as a violation.

### Current execution results (2026-12-06, Windows CPU, Python 3.13 environments under `_environments/`)

| Check | Result |
|---|---|
| Syntax validation of modified modules | PASS |
| Backend suite (`backend-py313`) | PASS — 47 collected, 46 passed, 1 skipped (PostgreSQL test, no `TEST_POSTGRES_ADMIN_URL`); includes `test_worker_publication.py` and `test_integrity_and_regression.py` |
| Original EXP04 suite (`ai-py313`) | PASS — 49 passed |
| Real frame-record validation | PASS — 88 frames, 97 observations, 3 tracks, 582 comparisons, 0 mismatches; worker COMPLIANT=46/UNKNOWN=51; helmet PRESENT=53/UNKNOWN=44; vest PRESENT=72/UNKNOWN=25 |
| Release manifest (83 payloads) | PASS — all hashes match |
| Release ZIP `computer_vision_v1.0.0.zip` (project root) | PASS — SHA-256 `443d1979…256646d3` matches the original release value |
| LAP 0.5.14 import and `lapjv` computation | PASS — 3×3 test, cost 5.0, assignment [1, 0, 2] |
| `git diff --check` | PASS |
| Standalone real tracked video inference (AI-INT-02A, ByteTrack + LAP) | PASS — chantier.mp4, 315/315 source frames, 63 processed, 137 observations, 3 tracks, 19/19 artifact checks; 1.92 FPS, RTF 0.384 |
| Backend worker real video smoke test | NOT RUN — next acceptance check, see AI_HANDOVER.md |

### Remaining runtime and test limitations

- Real tracked video inference through the backend worker has not been executed. The standalone run (AI-INT-02A) confirmed the layout `<output_dir>/<video_stem>/<session_id>`.
- LAP imported and computed correctly in this session, but Windows Application Control blocked `_lapjv.cp313-win_amd64.pyd` in an earlier session; the block is environment-dependent. No LAP replacement is permitted.
- Symlink rejection is tested on this host; Windows junctions/reparse points are tested only by simulating the reparse-point attribute; the cross-volume copy fallback is not exercised (tests run on one volume).
- GPU inference and PostgreSQL migration were not exercised in this run.

### Historical verification status (earlier sessions)

On the Windows CPU validation environment (Python 3.13.17), the unmodified private EXP04 release manifest verified all 83 payloads. Its original suite completed with **49 passed**. Independent adaptation of the private standalone `frame_records.json` verified 88 processed frames, 97 observations, three track IDs, and all 582 required field comparisons with zero mismatches. The temporal distribution was `COMPLIANT=46`, `UNKNOWN=51`; equipment distributions were helmet `PRESENT=53`, `UNKNOWN=44` and vest `PRESENT=72`, `UNKNOWN=25`. This validates frame-record compatibility, not end-to-end production readiness. Windows LAP restrictions remain environment-dependent and must be reported if they prevent a real tracking execution; the safety restrictions in this document continue to apply.

The clean CPU dependency installation completed in a fresh Windows virtual environment using Python 3.12.10. Installed key versions were `torch==2.14.1+cpu`, `torchvision==0.29.1+cpu`, `ultralytics==8.4.220`, `numpy==2.4.6`, `pandas==2.2.3`, `opencv-python==4.14.0.94`, and `pytest==8.4.2`. `cv2.__version__` reported `4.14.0`; pip metadata reported the distinct distribution version `4.14.0.94`. Exactly one OpenCV distribution was present, and `pip check` returned `No broken requirements found.` The validated release's Python 3.13.16 environment was not available on this host, so that exact interpreter has not been re-tested here.

The CPU installation command above was executed successfully. The GPU package index exposed the documented `torch==2.14.1+cu130` and `torchvision==0.29.1+cu130` wheels, but GPU installation/inference was not run. Backend tests passed (20 tests); the PostgreSQL 16 isolated migration test passed (1 test); frontend tests passed (3 tests); and the Vite production build completed.

The AI package directory currently contains only its placeholder and README; the validated EXP04 package and checkpoint are not installed. Therefore, worker protocol, model verification, and frame extraction have regression coverage with a fake `PPEPipeline`, but **actual EXP04 inference has not been installed or run**. The original 49 package tests could not be run without the package.

---

## 8. Team handover

See `AI_HANDOVER.md` for package delivery, validation results, limitations and remaining team responsibilities. Full FastAPI processing, PostgreSQL persistence, browser-compatible video conversion, React frontend validation, Docker deployment and cloud deployment remain the responsibility of the relevant team members.
