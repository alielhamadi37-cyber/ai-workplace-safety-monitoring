"""PostgreSQL migration lifecycle test for an explicitly configured test server.

Set TEST_POSTGRES_ADMIN_URL to a disposable PostgreSQL database URL. The test
creates and drops a uniquely named database; it never migrates the configured
admin database itself.
"""
from __future__ import annotations

import os
import re
import sys
import uuid
import unittest
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings
from app.models.ai_monitoring import IncidentLifecycleEvent, ProcessingSession, SuspectedIncident
from app.services.event_ingestion_service import coerce_raw_event_payload, ingest_lifecycle_event


class TestPostgresMigrations(unittest.TestCase):
    def test_migrations_preserve_existing_incident_data(self):
        admin_url_text = os.environ.get("TEST_POSTGRES_ADMIN_URL")
        if not admin_url_text:
            self.skipTest("Set TEST_POSTGRES_ADMIN_URL to run isolated PostgreSQL migration tests.")
        admin_url = make_url(admin_url_text)
        database_name = f"exp04_compat_test_{uuid.uuid4().hex[:12]}"
        if not re.fullmatch(r"[a-z0-9_]+", database_name):
            self.fail("Generated test database identifier was invalid.")
        admin_engine = create_engine(admin_url)
        created = False
        prior_database_url = os.environ.get("DATABASE_URL")
        try:
            with admin_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
                connection.execute(text(f'CREATE DATABASE "{database_name}"'))
                created = True
            test_url = admin_url.set(database=database_name)
            os.environ["DATABASE_URL"] = test_url.render_as_string(hide_password=False)
            get_settings.cache_clear()
            config = Config("backend/alembic.ini")
            command.upgrade(config, "head")
            test_engine = create_engine(test_url)
            try:
                with test_engine.begin() as connection:
                    connection.execute(text(
                        "INSERT INTO incidents (event_id, camera_id, violation_type, duration_seconds) "
                        "VALUES ('legacy-preserve-1', 'CAM-PG', 'NO_HELMET', 0)"
                    ))
                db = Session(test_engine)
                app_session = "postgres-app-session"
                db.add(ProcessingSession(
                    session_id=app_session, job_id="postgres-app-job", source_video="clip.mp4",
                    model_id="EXP04", model_version="1.0.0", inference_mode="real",
                    is_mock=False, status="RUNNING", processing_fps=5.0,
                    production_approved=False, human_review_required=True,
                    automatic_alerts=False, automatic_confirmation=False,
                ))
                db.commit()
                base_event = {
                    "schema_version": "1.0.0", "event_id": "postgres-open-1",
                    "event_type": "INCIDENT_OPENED", "timestamp_seconds": 1.0,
                    "incident": {
                        "incident_id": "postgres-incident-1", "session_id": "pipeline-inner-session",
                        "source_video": "clip.mp4", "model_id": "EXP04", "model_version": "1.0.0",
                        "track_id": 3, "equipment": "helmet", "violation_type": "no-helmet",
                        "status": "OPEN", "opened_at_seconds": 1.0,
                        "negative_observations": 1, "peak_negative_ratio": 0.7,
                        "human_review_required": True, "confirmed_violation": False,
                    }, "human_review_required": True, "automatic_alerts": False,
                }
                event = coerce_raw_event_payload(
                    base_event, fallback_session_id=app_session,
                    fallback_source_video="clip.mp4", fallback_camera_id=None,
                    application_session_id=app_session,
                )
                ingest_lifecycle_event(db, event, commit=False, original_payload={
                    "pipeline_session_id": "pipeline-inner-session", "event": base_event,
                })
                closed_payload = {
                    **base_event, "event_id": "postgres-close-1", "event_type": "INCIDENT_CLOSED",
                    "timestamp_seconds": 3.0,
                    "incident": {**base_event["incident"], "status": "CLOSED", "closed_at_seconds": 3.0, "duration_seconds": 2.0},
                }
                closed = coerce_raw_event_payload(
                    closed_payload, fallback_session_id=app_session,
                    fallback_source_video="clip.mp4", fallback_camera_id=None,
                    application_session_id=app_session,
                )
                ingest_lifecycle_event(db, closed, commit=False, original_payload={
                    "pipeline_session_id": "pipeline-inner-session", "event": closed_payload,
                })
                db.commit()
                duplicate = ingest_lifecycle_event(db, event)
                self.assertEqual(duplicate.status, "duplicate")
                self.assertEqual(db.query(IncidentLifecycleEvent).count(), 2)
                self.assertEqual(db.query(SuspectedIncident).one().session_id, app_session)
                self.assertEqual(db.query(IncidentLifecycleEvent).first().payload["pipeline_session_id"], "pipeline-inner-session")

                # A failed second event in a job transaction must roll back the first.
                rollback_payload = {**base_event, "event_id": "postgres-rollback-open", "incident": {**base_event["incident"], "incident_id": "postgres-rollback-incident"}}
                rollback_event = coerce_raw_event_payload(
                    rollback_payload, fallback_session_id=app_session,
                    fallback_source_video="clip.mp4", fallback_camera_id=None,
                    application_session_id=app_session,
                )
                ingest_lifecycle_event(db, rollback_event, commit=False)
                db.rollback()
                self.assertEqual(db.query(IncidentLifecycleEvent).count(), 2)
                db.close()
                command.downgrade(config, "base")
                with test_engine.connect() as connection:
                    row = connection.execute(text(
                        "SELECT event_id FROM incidents WHERE event_id='legacy-preserve-1'"
                    )).scalar_one()
                self.assertEqual(row, "legacy-preserve-1")
            finally:
                test_engine.dispose()
        finally:
            if prior_database_url is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = prior_database_url
            get_settings.cache_clear()
            if created:
                with admin_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
                    connection.execute(text(
                        f'SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = :name'
                    ), {"name": database_name})
                    connection.execute(text(f'DROP DATABASE IF EXISTS "{database_name}"'))
            admin_engine.dispose()


if __name__ == "__main__":
    unittest.main()
