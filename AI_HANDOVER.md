# AI Handover — EXP04 PPE Monitoring Pipeline (`computer_vision_v1.0.0`)

Scope: AI & Data Engineering and model integration. This document hands the validated AI component to the team members responsible for the backend, frontend, database, containerization and deployment.

> **Experimental academic prototype — not a production safety system.**
> `production_approved=false`, `human_review_required=true`, `automatic_alerts=false`, `automatic_confirmation=false`. Every suspected incident requires human review. Zero incidents in a run does not establish model accuracy.

---

## 1. Completed AI contribution

- Trained, evaluated and froze the EXP04 YOLO11n PPE model (release `1.0.0`).
- Packaged the standalone `computer_vision` pipeline: detection, ByteTrack person tracking, PPE-to-worker association, temporal verification, incident lifecycle, visualization.
- Built the isolated backend adapter (`backend/app/services/inference_service.py`, `backend/app/workers/inference_worker.py`, `backend/app/services/frame_records.py`): persistent subprocess worker, staging/publication of runs, pre- and post-initialization integrity checks, governance-flag enforcement, frame-record mapping.
- Added regression tests: `backend/tests/test_worker_publication.py`, `backend/tests/test_integrity_and_regression.py` (plus updates to `test_ai_integration.py` and its fixture).
- Executed a real standalone EXP04 video inference on Windows CPU (AI-INT-02A).

## 2. Validation results (Windows CPU, 2026-12-06)

| Check | Result |
|---|---|
| Backend regression suite | PASS — 46 passed, 1 skipped (PostgreSQL test, no `TEST_POSTGRES_ADMIN_URL`) |
| Original EXP04 regression suite | PASS — 49 passed |
| Real frame-record comparisons | PASS — 582 comparisons, 0 mismatches |
| Release payload hashes | PASS — 83/83 match `package_manifest.csv` |
| Release ZIP checksum | PASS — `443d197951812526485c9bf7b05437e27eee722b11299e70305083eb256646d3` |
| LAP 0.5.14 (`lapjv`) and ByteTrack | PASS — executed during real tracking |
| Real video artifact validation | PASS — 19/19 checks |

Real standalone run (`PPEPipeline.process_video`, `processing_fps=5.0`, `device="cpu"`):

| Metric | Value |
|---|---|
| Input | `test_videos/chantier.mp4` — 12.6 s, 2160 × 3840, 25 FPS, H.264 |
| Source frames read | 315 / 315 (`source_complete=true`) |
| Processed frames | 63 (5 FPS sampling) |
| Worker observations | 137 |
| Distinct track IDs | 3 |
| Raw states | COMPLIANT=124, UNKNOWN=12, SUSPECTED_VIOLATION=1 |
| Temporal states | COMPLIANT=118, UNKNOWN=19 |
| Suspected incidents / lifecycle events | 0 / 0 |
| Pipeline processing time | 32.8 s |
| End-to-end speed | 1.92 FPS |
| Real-time factor | 0.384 |
| Mean latency (ms) | detection 236.8, tracking 1.56, association 0.17, temporal 0.13, visualization 136.0, total frame 374.9 |

**Not validated by the AI contribution:** real FastAPI worker execution with the delivered package, PostgreSQL persistence, browser-compatible video conversion, React frontend, Docker and cloud deployment, GPU inference.

## 3. Model

| Property | Value |
|---|---|
| Model ID / version | `EXP04` / `1.0.0` (YOLO11n, inference resolution 960) |
| Checkpoint | `models/ppe_yolo11n_exp04_v1.0.0.pt` (not in Git) |
| Checkpoint SHA-256 | `1151a7a70dc658f19b4745d5b43fd6e7d3acf0878ef9385b8e43fda348de364d` |
| `configs/final_model_config_v1.0.0.json` SHA-256 | `89c9ebbdcdd11d356b0fe278076cbf3c7a026071bd9a1693a956caeacc0a68b5` |
| Classes | `0 helmet`, `1 no-helmet`, `2 no-vest`, `3 person`, `4 vest` |
| Independent test set | 90 images / 623 annotations; P 0.770, R 0.790, mAP50 0.772, mAP50-95 0.384; 0 of 3 operating-point acceptance criteria met |

Frozen thresholds are in `AI_INTEGRATION.md` §1. Do not override them.

## 4. Package delivery

Git contains only the reviewed public-safe part of the package under `ai/computer_vision_v1.0.0/`: `computer_vision/*.py`, `configs/*.json|*.yaml`, `contracts/*.json`, `tests/*.py`, `INSTALLATION.md`, `INTEGRATION.md`, `requirements*.txt`. These are byte-identical copies of the release files.

Not in Git (shared privately): model weights, `reports/` (including the required `reports/final_evaluation_summary.json`), `fixtures/`, `source_snapshot/`, manifests, datasets and videos.

The complete release is the private ZIP `computer_vision_v1.0.0.zip`, SHA-256 `443d197951812526485c9bf7b05437e27eee722b11299e70305083eb256646d3`.

### Extraction (PowerShell, from the repository root)

```powershell
(Get-FileHash .\computer_vision_v1.0.0.zip -Algorithm SHA256).Hash   # must equal 443D1979...256646D3
Expand-Archive .\computer_vision_v1.0.0.zip -DestinationPath .\ai\_extract
Copy-Item .\ai\_extract\computer_vision_v1.0.0\* .\ai\computer_vision_v1.0.0\ -Recurse -Force
Remove-Item .\ai\_extract -Recurse
```

Adjust the inner path if the ZIP root differs; the result must be:

```text
ai/computer_vision_v1.0.0/
├── computer_vision/        (pipeline.py, api.py, ...)
├── configs/                (final_model_config_v1.0.0.json, bytetrack_person_v1.0.0.yaml, ...)
├── contracts/
├── fixtures/
├── models/ppe_yolo11n_exp04_v1.0.0.pt
├── reports/final_evaluation_summary.json   (required at initialization)
├── source_snapshot/
├── tests/
├── demo.py, README.md, INSTALLATION.md, INTEGRATION.md
├── requirements.txt, requirements-dev.txt
└── package_manifest.csv
```

Verify the 83 payloads (Git Bash, inside `ai/computer_vision_v1.0.0`):

```bash
tail -n +2 package_manifest.csv | awk -F, '{print $4"  "$1}' | sha256sum -c --quiet && echo OK
```

Never edit release files; the pipeline verifies checkpoint and configuration hashes and refuses to start on mismatch.

## 5. Dependencies

Pinned in `ai/computer_vision_v1.0.0/requirements.txt` and `requirements-ai.txt`. Key versions: `torch==2.14.1`, `torchvision==0.29.1`, `ultralytics==8.4.220`, `lap==0.5.14`, `numpy==2.4.6`, `pandas==2.2.3`, `opencv-python==4.14.0.94`, `pytest==8.4.2`. Python 3.13 (validated 3.13.16 / 3.13.17).

- **CPU:** `pip install torch==2.14.1+cpu torchvision==0.29.1+cpu --index-url https://download.pytorch.org/whl/cpu`
- **GPU (untested):** `torch==2.14.1+cu130 torchvision==0.29.1+cu130` from the `cu130` index; needs a compatible NVIDIA driver.
- Install exactly one PyTorch build and one OpenCV distribution; run `pip check`.
- Windows Application Control may block LAP's `_lapjv` extension on some hosts. If so, report it; do not replace LAP.
- FFmpeg/ffprobe must be on `PATH`.

Full steps: `AI_INTEGRATION.md` §7.

## 6. Public API

```python
from computer_vision import PPEPipeline
pipeline = PPEPipeline(package_root="ai/computer_vision_v1.0.0", device="cpu", output_dir="runs")
info = pipeline.model_info()
result = pipeline.process_video(video_path="input.mp4", processing_fps=5.0, save_video=True)
# result keys: summary, run_dir, video_path, latency_df, incidents, events
```

Run layout: `<output_dir>/<video_stem>/<session_id>/` containing `summary.json`, `session_config.json`, `frame_records.json`, `incidents.json`, `evidence_index.json`, `events.jsonl`, `latency.csv`, `annotated.mp4`, `evidence/`.

## 7. Backend worker contract

See `AI_INTEGRATION.md` §3–§5. In short:

- The backend runs the pipeline in an isolated subprocess (`AI_PYTHON_EXECUTABLE`, `PYTHONPATH=AI_PACKAGE_DIR`), loaded once and serialized.
- Integrity and governance flags are checked before and after initialization.
- Runs are staged, validated and published into the application session directory.
- Frame records map to `FrameObservation` rows using `temporal_helmet.state`, `temporal_vest.state` and `temporal_overall_state`. `UNKNOWN` is never compliance and never a violation.
- Lifecycle events are `INCIDENT_OPENED` / `INCIDENT_CLOSED`; examples are in `ai/computer_vision_v1.0.0/contracts/`.
- Mock inference is opt-in only. Missing package or checkpoint returns HTTP 503.

## 8. Known limitations

- CPU throughput is 1.92 FPS end to end, slower than real time at 5 FPS sampling. Visualization is about 36% of frame time.
- `annotated.mp4` is MPEG-4 Part 2 and must be transcoded to H.264/yuv420p for browsers.
- The incident lifecycle was not exercised on real footage (0 incidents in `chantier.mp4`).
- Performance across sites, lighting and camera angles is unverified; operating-point acceptance criteria were not met.
- GPU inference has not been run.

## 9. Next integration acceptance check

**A real backend worker smoke test with the delivered package**:

1. Extract the ZIP and verify the hashes.
2. Configure `.env`.
3. Confirm `/model/health` returns `ready`.
4. Submit `test_videos/chantier.mp4` via `POST /processing/jobs` at 5 FPS.
5. Confirm the job completes with counts matching §2.

## 10. Remaining responsibilities (other team members)

- **Backend:** full FastAPI processing with the real worker, and the smoke test above.
- **Database:** PostgreSQL persistence and migrations against the real run.
- **Backend / Frontend:** browser-compatible video conversion and playback.
- **Frontend:** React validation of summaries, frames, incidents and the human review flow.
- **DevOps:** Docker images (AI interpreter, mounted package, optional GPU) and cloud deployment.

All of the above must preserve the safety restrictions at the top of this document.
