import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.modules.setdefault("yt_dlp", types.ModuleType("yt_dlp"))
import app


class DownloadResults(unittest.TestCase):
    def setUp(self):
        local = tempfile.TemporaryDirectory()
        self.addCleanup(local.cleanup)
        self.root = Path(local.name)
        self.output = self.root / "my local clip.mp4"
        self.output.write_bytes(b"synthetic media payload")
        (self.root / "unpublished.mp4").write_bytes(b"unrelated temporary media")
        self.client = app.app.test_client()
        override = patch.object(app, "DOWNLOADS_DIR", local.name)
        override.start()
        self.addCleanup(override.stop)

    def state(self, *, done=True, error="", filenames=None):
        return patch.object(app, "progress", {
            "done": done, "error": error,
            "filenames": [self.output.name] if filenames is None else filenames,
        })

    def test_published_successful_output_is_a_download(self):
        with self.state():
            response = self.client.get("/download/my%20local%20clip.mp4")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data, b"synthetic media payload")
            self.assertIn("attachment", response.headers["Content-Disposition"])
            self.assertIn(self.output.name, response.headers["Content-Disposition"])
            response.close()

    def test_unpublished_file_is_not_served(self):
        with self.state():
            response = self.client.get("/download/unpublished.mp4")
            self.assertEqual(response.status_code, 404)
            self.assertNotIn(b"unrelated temporary media", response.data)

    def test_pending_and_failed_jobs_do_not_offer_a_download(self):
        for state in ({"done": False}, {"error": "Synthetic job failure"}):
            with self.subTest(state=state), self.state(**state):
                self.assertEqual(self.client.get("/download/my%20local%20clip.mp4").status_code, 404)

    def test_missing_published_output_is_not_exposed(self):
        self.output.unlink()
        with self.state():
            self.assertEqual(self.client.get("/download/my%20local%20clip.mp4").status_code, 404)
