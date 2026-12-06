"""Focused tests for worker staging validation and artifact publication (AI-INT-01.1 Task 2)."""
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_WORKER = Path(__file__).resolve().parents[1] / "app" / "workers" / "inference_worker.py"
_spec = importlib.util.spec_from_file_location("worker_under_test", _WORKER)
w = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(w)


class WorkerPublicationTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()
        self.staging = self.root / w.STAGING_DIR_NAME
        self.staging.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def _make_run(self, session="pipe-1", stem=None):
        parent = self.staging / stem if stem else self.staging
        run = parent / session
        (run / "evidence").mkdir(parents=True)
        (run / "annotated.mp4").write_bytes(b"video")
        (run / "evidence" / "a.jpg").write_bytes(b"img")
        (run / "evidence_index.json").write_text(json.dumps({"a": str(run / "evidence" / "a.jpg"), "b": "evidence/a.jpg"}))
        return run

    def test_session_id_validation(self):
        self.assertEqual(w.validate_session_id("sess-0123abcd"), "sess-0123abcd")
        for bad in ("", None, "..", "../x", "a/b", "a\\b", ".exp04-worker-staging", "x" * 200, "C:"):
            with self.assertRaises(w.PublicationError):
                w.validate_session_id(bad)

    def test_roots_must_not_overlap(self):
        with self.assertRaises(w.PublicationError):
            w.assert_roots_disjoint(self.staging, self.staging)
        with self.assertRaises(w.PublicationError):
            w.assert_roots_disjoint(self.staging, self.staging / "x")
        with self.assertRaises(w.PublicationError):
            w.assert_roots_disjoint(self.staging, self.root)
        w.assert_roots_disjoint(self.staging, self.root / "sess-1")

    def test_run_dir_validation(self):
        run = self._make_run(stem="clip")
        self.assertEqual(w.validate_run_dir(run, self.staging, "clip", "pipe-1", set()), run.resolve())
        with self.assertRaises(w.PublicationError):  # previously generated
            w.validate_run_dir(run, self.staging, "clip", "pipe-1", {run.resolve()})
        with self.assertRaises(w.PublicationError):  # session mismatch
            w.validate_run_dir(run, self.staging, "clip", "pipe-2", set())
        with self.assertRaises(w.PublicationError):  # unrelated video
            w.validate_run_dir(run, self.staging, "other", "pipe-1", set())
        outside = self.root / "pipe-1"
        outside.mkdir()
        with self.assertRaises(w.PublicationError):  # outside staging
            w.validate_run_dir(outside, self.staging, "clip", "pipe-1", set())

    def test_video_validation(self):
        run = self._make_run()
        self.assertEqual(w.validate_video(str(run / "annotated.mp4"), run, True), Path("annotated.mp4"))
        self.assertIsNone(w.validate_video(None, run, False))
        with self.assertRaises(w.PublicationError):
            w.validate_video(None, run, True)
        with self.assertRaises(w.PublicationError):
            w.validate_video(str(run / "evidence_index.json"), run, True)
        (self.root / "x.mp4").write_bytes(b"v")
        with self.assertRaises(w.PublicationError):
            w.validate_video(str(self.root / "x.mp4"), run, True)
        with self.assertRaises(w.PublicationError):
            w.validate_video(str(run / "evidence"), run, True)

    def test_evidence_references_relativized(self):
        run = self._make_run()
        index = json.loads((run / "evidence_index.json").read_text())
        index["c"] = str(self.root / "elsewhere.jpg")
        out = w.relativize_evidence(index, run.resolve())
        self.assertEqual(out["a"], "evidence/a.jpg")
        self.assertEqual(out["b"], "evidence/a.jpg")
        self.assertEqual(out["c"], str(self.root / "elsewhere.jpg"))

    def test_publish_moves_run_and_cleans_staging(self):
        run = self._make_run(stem="clip")
        other = self._make_run(session="unrelated", stem="clip")
        user_file = self.root / "keep.txt"
        user_file.write_text("x")
        final = w.publish_run(run, self.staging, self.root / "sess-1", "pipe-1")
        self.assertTrue((final / "annotated.mp4").is_file())
        self.assertFalse(run.exists())
        self.assertTrue(other.exists())  # unrelated run untouched
        self.assertTrue(user_file.exists())
        self.assertEqual([p.name for p in (self.root / "sess-1").iterdir()], ["pipe-1"])
        with self.assertRaises(w.PublicationError):  # no overwrite
            w.publish_run(self._make_run(stem="clip2"), self.staging, self.root / "sess-1", "pipe-1")

    def test_publish_failure_removes_temporary_directory(self):
        run = self._make_run()
        real = w.assert_safe_tree
        calls = {"n": 0}

        def fail_second(path):
            calls["n"] += 1
            if calls["n"] == 2:
                raise w.PublicationError("boom")
            return real(path)

        with mock.patch.object(w, "assert_safe_tree", side_effect=fail_second):
            with self.assertRaises(w.PublicationError):
                w.publish_run(run, self.staging, self.root / "sess-2", "pipe-1")
        self.assertEqual(list((self.root / "sess-2").iterdir()), [])

    def test_remove_staging_run_refuses_outside_paths(self):
        with self.assertRaises(w.PublicationError):
            w.remove_staging_run(self.staging, self.staging)
        outside = self.root / "outside"
        outside.mkdir()
        with self.assertRaises(w.PublicationError):
            w.remove_staging_run(outside, self.staging)
        self.assertTrue(outside.exists())

    def test_symlinks_and_junctions_rejected(self):
        run = self._make_run()
        target = self.root / "secret.txt"
        target.write_text("s")
        try:
            os.symlink(target, run / "evidence" / "link.jpg")
        except (OSError, NotImplementedError):
            self.skipTest("Symlink creation not permitted on this host.")
        with self.assertRaises(w.PublicationError):
            w.assert_safe_tree(run)
        with self.assertRaises(w.PublicationError):
            w.publish_run(run, self.staging, self.root / "sess-3", "pipe-1")
        self.assertTrue(run.exists() and target.exists())

    def test_reparse_attribute_detected(self):
        run = self._make_run()
        real_lstat = os.lstat
        fake = mock.Mock(wraps=real_lstat(run))

        class St:
            st_mode = real_lstat(run).st_mode
            st_file_attributes = w._FILE_ATTRIBUTE_REPARSE_POINT

        with mock.patch.object(w.os, "lstat", side_effect=lambda p: St() if Path(p) == run else real_lstat(p)):
            self.assertTrue(w._is_link_or_reparse(run))
        del fake


if __name__ == "__main__":
    unittest.main()
