# Backend Integration Contract

## Component

Computer Vision v1.0.0

Model: EXP04 — YOLO11n

## Public interface

    from computer_vision import PPEPipeline

    pipeline = PPEPipeline(
        package_root="/path/to/computer_vision_v1.0.0",
        device="auto",
        output_dir="/path/to/runs"
    )

Initialize the model once during application startup.

## Video processing

    result = pipeline.process_video(
        video_path="/path/to/input.mp4",
        processing_fps=5.0,
        save_video=True
    )

The validated processing frequency is 5 FPS.

## Returned Python object

The result contains:

- summary: dictionary
- run_dir: pathlib.Path
- video_path: pathlib.Path or None
- latency_df: pandas.DataFrame
- incidents: list
- events: list

## JSON-compatible response

Convert Path objects to strings and omit or serialize
the pandas DataFrame before returning a FastAPI response.

Example:

    response = {
        "summary": result["summary"],
        "run_dir": str(result["run_dir"]),
        "video_path": (
            str(result["video_path"])
            if result["video_path"] is not None
            else None
        ),
        "incidents": result["incidents"],
        "events": result["events"]
    }

Do not expose unrestricted local filesystem paths to
external clients. Use authenticated artifact identifiers
or controlled download endpoints.

## Processing model

The current implementation processes complete video files.

It does not yet expose a continuous CCTV streaming API
or asynchronous incident callbacks.

Events are generated during processing and returned
after video processing completes.

## FastAPI recommendations

- Load the model once during application startup.
- Validate video files before processing.
- Restrict video size and duration.
- Store each upload in an isolated directory.
- Use unique application job identifiers.
- Execute blocking video processing in a worker.
- Avoid simultaneous GPU processing sessions initially.
- Do not accept arbitrary filesystem paths from clients.
- Record model and configuration hashes.
- Preserve processing errors and incomplete-source status.

The package lock serializes processing inside one Python
process. It is not a distributed lock.

## Incident events

Supported lifecycle event types:

- INCIDENT_OPENED
- INCIDENT_CLOSED

Use the event_id as an idempotency key.

Use incident_id to associate opening and closing events.

Track IDs are local to a processing session and do not
represent globally unique worker identities.

## Human review

Every suspected incident requires human review.

Closing an incident does not confirm that a violation
occurred.

UNKNOWN means evidence is insufficient or conflicting.
It must not be interpreted as compliance.

Automatic external notifications and automatic violation
confirmation must remain disabled.

## PostgreSQL recommendations

Store:

- Processing sessions
- Model versions
- Suspected incidents
- Lifecycle events
- Evidence references
- Human review decisions

Apply a unique constraint to event_id.

## n8n testing

Use the synthetic fixtures:

    fixtures/incident_lifecycle_test.jsonl

The supplied events have:

- synthetic = true
- test_only = true
- automatic_alerts = false

Never forward these synthetic events to real notification
channels.

Route them only to a sandbox workflow.

## Integration acceptance

The computer vision package passed:

- 49 automated tests
- 15 cached regression comparisons
- 15 standalone GPU regression comparisons
- 8 standalone output artifact checks

Independent image-level acceptance targets were not met.

Prototype integration is allowed.
Autonomous production use is not approved.
