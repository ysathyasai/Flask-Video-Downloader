import sys
import threading
import types
import unittest
from unittest.mock import patch

sys.modules.setdefault("yt_dlp", types.ModuleType("yt_dlp"))
import app


class JobStartup(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        self.lock = threading.Lock()
        self.state = {"status": "Waiting...", "percent": 0, "done": False, "error": ""}
        overrides = patch.multiple(app, download_lock=self.lock, progress=self.state)
        overrides.start()
        self.addCleanup(overrides.stop)
        thread_stub = patch.object(app.threading, "Thread")
        self.thread = thread_stub.start()
        self.addCleanup(thread_stub.stop)

    def submit(self):
        return self.client.post("/", data={"url": "https://media.invalid/sample", "quality": "720"})

    def test_progress_refresh_does_not_submit_second_download(self):
        response = self.submit()
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], "/job")
        before = self.state.copy()
        for _ in range(2):
            page = self.client.get(response.headers["Location"])
            self.assertEqual(page.status_code, 200)
            self.assertIn(b'id="progress-meter"', page.data)
        self.assertEqual(self.client.get("/progress").json, before)
        self.thread.return_value.start.assert_called_once()

    def test_opening_status_before_a_job_returns_to_the_form(self):
        page = self.client.get("/job", follow_redirects=True)
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.request.path, "/")
        self.assertIn(b"Media URL", page.data)
        self.thread.assert_not_called()
        self.assertFalse(self.lock.locked())

    def test_second_submission_keeps_running_progress_unchanged(self):
        self.assertEqual(self.submit().status_code, 303)
        self.assertTrue(self.lock.locked())
        self.state.update(status="Downloading... 31%", percent=31)
        before = self.state.copy()

        response = self.submit()
        self.assertEqual(response.status_code, 409)
        self.assertIn(b"No second job was started", response.data)
        self.assertEqual(self.client.get("/progress").json, before)
        self.thread.assert_called_once()
        self.thread.return_value.start.assert_called_once()

    def test_thread_start_failure_returns_error_and_next_submission_can_start(self):
        self.thread.return_value.start.side_effect = [RuntimeError("synthetic thread detail"), None]
        self.assertEqual(self.submit().status_code, 503)
        self.assertFalse(self.lock.locked())
        result = self.client.get("/progress").json
        self.assertTrue(result["done"])
        self.assertEqual(result["status"], "Error")
        self.assertNotIn("synthetic thread detail", result["error"])

        self.assertEqual(self.submit().status_code, 303)
        self.assertTrue(self.lock.locked())
        self.assertFalse(self.client.get("/progress").json["done"])

    def test_thread_creation_failure_releases_reservation(self):
        self.thread.side_effect = RuntimeError("synthetic thread allocation failure")
        self.assertEqual(self.submit().status_code, 503)
        self.assertFalse(self.lock.locked())
        self.assertTrue(self.client.get("/progress").json["done"])
        self.thread.return_value.start.assert_not_called()
