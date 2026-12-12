import sys
import threading
import types
import unittest
from contextlib import contextmanager
from unittest.mock import patch

sys.modules.setdefault("yt_dlp", types.ModuleType("yt_dlp"))
import app


class WorkerErrors(unittest.TestCase):
    def run_worker(self, error=None):
        state = {"status": "Starting...", "percent": 0, "done": False, "error": ""}
        lock = threading.Lock()
        self.assertTrue(lock.acquire())

        def extract_info(url, *, download):
            if error is not None:
                raise error
            return {"title": "Synthetic audio"}

        @contextmanager
        def fake_downloader(options):
            yield types.SimpleNamespace(extract_info=extract_info)

        with (
            patch.object(app, "progress", state),
            patch.object(app.app.logger, "warning"),
            patch.object(app, "download_lock", lock),
            patch.object(app, "get_effective_cookies_path", return_value=None),
            patch.object(app.os, "makedirs"),
            patch.object(app.shutil, "which", return_value="/mock/bin/tool"),
            patch.object(app.yt_dlp, "YoutubeDL", side_effect=fake_downloader, create=True),
            patch.object(app, "downloaded_files", return_value=[]),
        ):
            app.download_video("https://media.invalid/sample", "720", False, "audio")
            result = app.app.test_client().get("/progress").json
        self.assertFalse(lock.locked())
        self.assertTrue(result["done"])
        self.assertEqual(result["status"], "Error")
        return result

    def test_empty_worker_exception_is_not_reported_as_success(self):
        result = self.run_worker(RuntimeError())
        self.assertEqual(result["error"], "The download could not be completed. Check the URL and try again.")

    def test_worker_details_are_not_returned_to_the_browser(self):
        result = self.run_worker(RuntimeError("Synthetic internal process detail"))
        self.assertEqual(result["error"], "The download could not be completed. Check the URL and try again.")

    def test_no_output_preserves_a_clear_failure_reason(self):
        result = self.run_worker()
        self.assertEqual(result["error"], "The download finished without creating an audio file.")
