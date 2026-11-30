"""baseline and ai integration schema

Revision ID: 0001_ai_integration
Revises:
Create Date: 2026-11-30 00:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0001_ai_integration"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "incidents" not in existing_tables:
        op.create_table(
            "incidents",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("event_id", sa.String(length=100), nullable=False),
            sa.Column("camera_id", sa.String(length=50), nullable=False),
            sa.Column("worker_track_id", sa.Integer(), nullable=True),
            sa.Column("violation_type", sa.String(length=30), nullable=False),
            sa.Column("confidence", sa.Float(), nullable=True),
            sa.Column("duration_seconds", sa.Float(), nullable=False, server_default="0"),
            sa.Column(
                "timestamp",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column("image_path", sa.String(length=255), nullable=True),
        )
        op.create_index("ix_incidents_id", "incidents", ["id"], unique=False)
        op.create_index("ix_incidents_event_id", "incidents", ["event_id"], unique=True)
    else:
        with op.batch_alter_table("incidents") as batch_op:
            batch_op.alter_column("confidence", existing_type=sa.Float(), nullable=True)

    if "processing_sessions" not in existing_tables:
        op.create_table(
            "processing_sessions",
            sa.Column("session_id", sa.String(length=64), primary_key=True, nullable=False),
            sa.Column("job_id", sa.String(length=64), nullable=False),
            sa.Column("camera_id", sa.String(length=64), nullable=True),
            sa.Column("source_video", sa.String(length=255), nullable=False),
            sa.Column("original_filename", sa.String(length=255), nullable=True),
            sa.Column("model_id", sa.String(length=64), nullable=False),
            sa.Column("model_version", sa.String(length=32), nullable=False),
            sa.Column("model_sha256", sa.String(length=64), nullable=True),
            sa.Column("config_sha256", sa.String(length=64), nullable=True),
            sa.Column("inference_mode", sa.String(length=32), nullable=False),
            sa.Column("is_mock", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("device_used", sa.String(length=32), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("processing_fps", sa.Float(), nullable=False),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column("summary_stats", sa.JSON(), nullable=True),
            sa.Column("source_completion_status", sa.String(length=64), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("input_artifact_relpath", sa.String(length=512), nullable=True),
            sa.Column("output_dir_relpath", sa.String(length=512), nullable=True),
            sa.Column("annotated_video_relpath", sa.String(length=512), nullable=True),
            sa.Column("artifact_references", sa.JSON(), nullable=True),
            sa.Column("production_approved", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("human_review_required", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("automatic_alerts", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("automatic_confirmation", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
        op.create_index("ix_processing_sessions_job_id", "processing_sessions", ["job_id"], unique=True)
        op.create_index("ix_processing_sessions_camera_id", "processing_sessions", ["camera_id"], unique=False)
        op.create_index("ix_processing_sessions_status", "processing_sessions", ["status"], unique=False)

    if "suspected_incidents" not in existing_tables:
        op.create_table(
            "suspected_incidents",
            sa.Column("incident_id", sa.String(length=64), primary_key=True, nullable=False),
            sa.Column(
                "session_id",
                sa.String(length=64),
                sa.ForeignKey("processing_sessions.session_id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("camera_id", sa.String(length=64), nullable=True),
            sa.Column("source_video", sa.String(length=255), nullable=True),
            sa.Column("model_id", sa.String(length=64), nullable=False),
            sa.Column("model_version", sa.String(length=32), nullable=False),
            sa.Column("worker_track_id", sa.Integer(), nullable=False),
            sa.Column("equipment_type", sa.String(length=32), nullable=False),
            sa.Column("violation_type", sa.String(length=32), nullable=False),
            sa.Column("raw_violation_type", sa.String(length=32), nullable=False),
            sa.Column("lifecycle_status", sa.String(length=32), nullable=False),
            sa.Column("review_status", sa.String(length=32), nullable=False),
            sa.Column("human_review_required", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("confirmed_violation", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("review_notes", sa.Text(), nullable=True),
            sa.Column("reviewed_by", sa.String(length=100), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("opened_at_seconds", sa.Float(), nullable=False),
            sa.Column("closed_at_seconds", sa.Float(), nullable=True),
            sa.Column("duration_seconds", sa.Float(), nullable=True),
            sa.Column("closure_reason", sa.String(length=100), nullable=True),
            sa.Column("negative_observations", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("peak_negative_ratio", sa.Float(), nullable=True),
            sa.Column("evidence_references", sa.JSON(), nullable=True),
            sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("is_mock", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
        )
        op.create_index("ix_suspected_incidents_session_id", "suspected_incidents", ["session_id"], unique=False)
        op.create_index("ix_suspected_incidents_camera_id", "suspected_incidents", ["camera_id"], unique=False)
        op.create_index("ix_suspected_incidents_violation_type", "suspected_incidents", ["violation_type"], unique=False)
        op.create_index("ix_suspected_incidents_lifecycle_status", "suspected_incidents", ["lifecycle_status"], unique=False)
        op.create_index("ix_suspected_incidents_review_status", "suspected_incidents", ["review_status"], unique=False)
        op.create_index("ix_suspected_incidents_is_synthetic", "suspected_incidents", ["is_synthetic"], unique=False)
        op.create_index(
            "ix_suspected_incidents_session_track",
            "suspected_incidents",
            ["session_id", "worker_track_id"],
            unique=False,
        )

    if "incident_lifecycle_events" not in existing_tables:
        op.create_table(
            "incident_lifecycle_events",
            sa.Column("event_id", sa.String(length=100), primary_key=True, nullable=False),
            sa.Column(
                "incident_id",
                sa.String(length=64),
                sa.ForeignKey("suspected_incidents.incident_id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "session_id",
                sa.String(length=64),
                sa.ForeignKey("processing_sessions.session_id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("schema_version", sa.String(length=32), nullable=False),
            sa.Column("event_type", sa.String(length=32), nullable=False),
            sa.Column("timestamp_seconds", sa.Float(), nullable=False),
            sa.Column("payload", sa.JSON(), nullable=False),
            sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("test_only", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column(
                "ingested_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
        )
        op.create_index("ix_incident_lifecycle_events_incident_id", "incident_lifecycle_events", ["incident_id"], unique=False)
        op.create_index("ix_incident_lifecycle_events_session_id", "incident_lifecycle_events", ["session_id"], unique=False)
        op.create_index("ix_incident_lifecycle_events_event_type", "incident_lifecycle_events", ["event_type"], unique=False)
        op.create_index("ix_incident_lifecycle_events_is_synthetic", "incident_lifecycle_events", ["is_synthetic"], unique=False)
        op.create_index("ix_incident_lifecycle_events_test_only", "incident_lifecycle_events", ["test_only"], unique=False)

    if "frame_observations" not in existing_tables:
        op.create_table(
            "frame_observations",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column(
                "session_id",
                sa.String(length=64),
                sa.ForeignKey("processing_sessions.session_id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("frame_index", sa.Integer(), nullable=False),
            sa.Column("timestamp_seconds", sa.Float(), nullable=False),
            sa.Column("worker_track_id", sa.Integer(), nullable=True),
            sa.Column("worker_state", sa.String(length=32), nullable=False),
            sa.Column("helmet_state", sa.String(length=32), nullable=False),
            sa.Column("vest_state", sa.String(length=32), nullable=False),
            sa.Column("person_confidence", sa.Float(), nullable=True),
            sa.Column("helmet_confidence", sa.Float(), nullable=True),
            sa.Column("vest_confidence", sa.Float(), nullable=True),
            sa.Column("bbox", sa.JSON(), nullable=True),
            sa.Column("raw_observation", sa.JSON(), nullable=True),
        )
        op.create_index("ix_frame_observations_session_id", "frame_observations", ["session_id"], unique=False)
        op.create_index("ix_frame_observations_frame_index", "frame_observations", ["frame_index"], unique=False)
        op.create_index("ix_frame_observations_worker_track_id", "frame_observations", ["worker_track_id"], unique=False)
        op.create_index(
            "ix_frame_observations_session_frame",
            "frame_observations",
            ["session_id", "frame_index"],
            unique=False,
        )


def downgrade() -> None:
    op.drop_table("frame_observations")
    op.drop_table("incident_lifecycle_events")
    op.drop_table("suspected_incidents")
    op.drop_table("processing_sessions")
    # Preserve the legacy incidents table and its data on downgrade.
