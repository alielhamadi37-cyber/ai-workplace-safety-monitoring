"""AI-INT-01.1 Tasks 3-4: pre-init integrity, strict metadata and remaining regressions.

All fixtures are synthetic; no private EXP04 artifacts are used.
"""
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services import inference_service as svc  # noqa: E402
from app.services.frame_records import load_frame_records, observations_from_frame_records  # noqa: E402

_spec = importlib.util.spec_from_file_location("worker_regression", BACKEND_DIR / "app" / "workers" / "inference_worker.py")
w = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(w)

CLASSES = {0: "helmet", 1: "no-helmet", 2: "no-vest", 3: "person", 4: "vest"}


class _Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()
        self.pkg = self.root / "pkg"
        (self.pkg / "configs").mkdir(parents=True)
        (self.pkg / "computer_vision").mkdir()
        (self.pkg / "computer_vision" / "__init__.py").write_text("")
        self.model = self.root / "model.pt"
        self.model.write_bytes(b"synthetic-model")
        self.config = self.pkg / "configs" / "final_model_config_v1.0.0.json"
        self.config.write_text('{"frozen": true}')
        self.model_sha = hashlib.sha256(self.model.read_bytes()).hexdigest()
        self.config_sha = hashlib.sha256(self.config.read_bytes()).hexdigest()
        self.hash_patch = mock.patch.dict(svc.EXP04_MODEL_SPEC, {"expected_model_sha256": self.model_sha, "expected_config_sha256": self.config_sha})
        self.hash_patch.start()
        self.settings = SimpleNamespace(
            ai_package_dir=self.pkg, ai_model_path=self.model, ai_inference_enabled=True,
            ai_device="cpu", ai_python_executable=None, resolved_path=lambda p: Path(p),
            ai_worker_startup_timeout_seconds=1.0, ai_worker_processing_timeout_seconds=1.0,
        )
        self.adapter = svc.PersistentWorkerInferenceAdapter(self.settings)

    def tearDown(self):
        self.hash_patch.stop()
        self._tmp.cleanup()

    def info(self, **overrides):
        base = {
            "model_id": "EXP04", "model_version": "1.0.0", "model_sha256": self.model_sha,
            "configuration_sha256": self.config_sha, "class_names": dict(CLASSES),
            "production_approved": False, "human_review_required": True,
            "automatic_alerts": False, "automatic_confirmation": False,
        }
        base.update(overrides)
        return base


class PreInitIntegrityTests(_Base):
    def test_valid_files_pass(self):
        self.adapter._preinit_verify(self.pkg, self.model)

    def test_integrity_failure_prevents_worker_startup(self):
        cases = {
            "checkpoint": lambda: self.model.write_bytes(b"tampered"),
            "config": lambda: self.config.write_text('{"frozen": false}'),
            "missing_config": lambda: self.config.unlink(),
        }
        for name, tamper in cases.items():
            with self.subTest(name):
                self.setUp_files_reset()
                tamper()
                with mock.patch.object(svc.subprocess, "Popen") as popen:
                    with self.assertRaises(svc.InferenceUnavailableError):
                        self.adapter._ensure_started(self.root / "out")
                    popen.assert_not_called()
                self.assertIn("pre-initialization", self.adapter.initialization_error)
                self.assertFalse(self.adapter.is_initialized())

    def setUp_files_reset(self):
        self.model.write_bytes(b"synthetic-model")
        self.config.write_text('{"frozen": true}')

    def test_other_config_file_with_right_hash_is_not_accepted(self):
        self.config.rename(self.pkg / "configs" / "other.json")
        with self.assertRaises(svc.InferenceUnavailableError):
            self.adapter._preinit_verify(self.pkg, self.model)


class StrictMetadataTests(_Base):
    def test_actual_class_names_shapes_accepted(self):
        for mapping in (dict(CLASSES), {str(k): v for k, v in CLASSES.items()}, [CLASSES[i] for i in range(5)]):
            with self.subTest(mapping=mapping):
                self.assertEqual(self.adapter._verify_model_info(self.info(class_names=mapping), self.pkg, self.model)["model_id"], "EXP04")

    def test_consistent_aliases_accepted(self):
        info = self.info(names=dict(CLASSES), checkpoint_sha256=self.model_sha, config_sha256=self.config_sha, model="EXP04", version="1.0.0")
        self.adapter._verify_model_info(info, self.pkg, self.model)

    def test_rejections(self):
        bad = {
            "malformed_id_text": self.info(class_names={"zero": "helmet", 1: "no-helmet", 2: "no-vest", 3: "person", 4: "vest"}),
            "malformed_id_float": self.info(class_names={0.0: "helmet", 1: "no-helmet", 2: "no-vest", 3: "person", 4: "vest"}),
            "malformed_id_bool": self.info(class_names={False: "helmet", 1: "no-helmet", 2: "no-vest", 3: "person", 4: "vest"}),
            "duplicate_normalized": self.info(class_names={0: "helmet", "0": "helmet", 1: "no-helmet", 2: "no-vest", 3: "person", 4: "vest"}),
            "invalid_mapping_type": self.info(class_names="helmet,person"),
            "alias_disagree_classes": self.info(names={**CLASSES, 4: "other"}),
            "alias_disagree_sha": self.info(checkpoint_sha256="1" * 64),
            "alias_disagree_model": self.info(model="EXP05"),
            "wrong_model": self.info(model_id="EXP03"),
            "wrong_version": self.info(model_version="1.0.1"),
            "wrong_checkpoint": self.info(model_sha256="0" * 64),
            "wrong_config": self.info(configuration_sha256="0" * 64),
            "production_true": self.info(production_approved=True),
            "production_int": self.info(production_approved=0 + 1),
            "review_false": self.info(human_review_required=False),
            "review_int": self.info(human_review_required=1),
            "alerts_zero_like": self.info(automatic_alerts="false"),
            "confirmation_true": self.info(automatic_confirmation=True),
        }
        for name, info in bad.items():
            with self.subTest(name):
                with self.assertRaises(svc.InferenceExecutionError):
                    self.adapter._verify_model_info(info, self.pkg, self.model)


class TemporalContractTests(unittest.TestCase):
    def _obs(self, worker):
        return observations_from_frame_records([{"source_frame": 1, "timestamp_seconds": 0.2, "workers": [worker]}])[0]

    def test_legacy_fields_still_supported(self):
        o = self._obs({"track_id": 1, "temporal_helmet_state": "PRESENT", "vest_temporal_state": "SUSPECTED_ABSENT", "temporal_overall_state": "SUSPECTED_VIOLATION"})
        self.assertEqual((o["helmet_state"], o["vest_state"], o["worker_state"]), ("PRESENT", "SUSPECTED_ABSENT", "SUSPECTED_VIOLATION"))

    def test_nested_temporal_overrides_contradictory_legacy(self):
        o = self._obs({"track_id": 2, "temporal_helmet": {"state": "UNKNOWN"}, "temporal_helmet_state": "PRESENT",
                       "temporal_vest": {"state": "PRESENT"}, "temporal_vest_state": "SUSPECTED_ABSENT", "temporal_overall_state": "UNKNOWN"})
        self.assertEqual((o["helmet_state"], o["vest_state"]), ("UNKNOWN", "PRESENT"))

    def test_unknown_preserved(self):
        o = self._obs({"track_id": 3, "raw_ppe_states": {"helmet": "PRESENT", "vest": "PRESENT"}})
        self.assertEqual((o["helmet_state"], o["vest_state"], o["worker_state"]), ("UNKNOWN", "UNKNOWN", "UNKNOWN"))
        o = self._obs({"track_id": 3, "temporal_helmet": {"state": "WEIRD"}, "temporal_overall_state": "COMPLIANT_MAYBE"})
        self.assertEqual((o["helmet_state"], o["worker_state"]), ("UNKNOWN", "UNKNOWN"))


class PublicationRegressionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()
        self.staging = self.root / w.STAGING_DIR_NAME
        self.staging.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, session, stem="clip", frames=True):
        run = self.staging / stem / session
        run.mkdir(parents=True)
        (run / "annotated.mp4").write_bytes(session.encode())
        if frames:
            (run / "frame_records.json").write_text(json.dumps([{"source_frame": 0, "workers": [{"track_id": 1, "temporal_overall_state": "UNKNOWN"}]}]))
        return run

    def test_two_sequential_jobs_isolated_and_staging_cleaned(self):
        published = []
        for app_session, pipe in (("sess-a", "pipe-a"), ("sess-b", "pipe-b")):
            before = {p.resolve() for p in self.staging.rglob("*") if p.is_dir()}
            run = self._run(pipe)
            run = w.validate_run_dir(run, self.staging, "clip", pipe, before)
            final = w.publish_run(run, self.staging, self.root / app_session, pipe)
            w.remove_staging_run(run, self.staging)
            published.append(final)
            self.assertEqual(len(load_frame_records(final)), 1)
        self.assertNotEqual(published[0].parent, published[1].parent)
        self.assertEqual((published[0] / "annotated.mp4").read_bytes(), b"pipe-a")
        self.assertEqual((published[1] / "annotated.mp4").read_bytes(), b"pipe-b")
        self.assertEqual(list(self.staging.iterdir()), [])

    def test_missing_required_artifacts_rejected(self):
        run = self._run("pipe-m", frames=False)
        (run / "annotated.mp4").unlink()
        with self.assertRaises(w.PublicationError):
            w.validate_video(None, run, required=True)
        with self.assertRaises(ValueError):
            load_frame_records(run)

    def test_invalid_video_rejected_before_publication(self):
        run = self._run("pipe-v")
        for bad in (str(self.root / "x.mp4"), "../../x.mp4", str(run / "frame_records.json")):
            with self.subTest(bad):
                with self.assertRaises(w.PublicationError):
                    w.validate_video(bad, run, required=True)
        self.assertTrue(run.exists())
        self.assertFalse((self.root / "sess-v").exists())

    def test_invalid_application_session_ids(self):
        for bad in ("../sess", "sess/../../x", "", " ", "sess id", w.STAGING_DIR_NAME):
            with self.subTest(bad):
                with self.assertRaises(w.PublicationError):
                    w.validate_session_id(bad)

    def test_unsafe_nested_link_rejected(self):
        run = self._run("pipe-l")
        nested = run / "evidence" / "deep"
        nested.mkdir(parents=True)
        outside = self.root / "outside"
        outside.mkdir()
        try:
            os.symlink(outside, nested / "escape", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlink creation is not permitted on this host.")
        with self.assertRaises(w.PublicationError):
            w.publish_run(run, self.staging, self.root / "sess-l", "pipe-l")
        self.assertTrue(run.exists() and outside.exists())

    def test_linked_run_component_rejected(self):
        real = self.root / "real-run" / "pipe-j"
        real.mkdir(parents=True)
        try:
            os.symlink(self.root / "real-run", self.staging / "clip", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlink creation is not permitted on this host.")
        with self.assertRaises(w.PublicationError):
            w.validate_run_dir(self.staging / "clip" / "pipe-j", self.staging, "clip", "pipe-j", set())


if __name__ == "__main__":
    unittest.main()
