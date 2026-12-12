import sys
import threading
import types
import unittest
from unittest.mock import patch

sys.modules.setdefault("yt_dlp", types.ModuleType("yt_dlp"))
import app


class DownloadForm(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        self.lock = threading.Lock()
        self.state = {"status": "Waiting...", "percent": 0, "done": False, "error": ""}
        overrides = patch.multiple(app, download_lock=self.lock, progress=self.state)
        overrides.start()
        self.addCleanup(overrides.stop)
        self.thread = self.enterContext(patch.object(app.threading, "Thread"))

    def test_native_selects_have_labels_options_and_defaults(self):
        page = self.client.get("/").data
        for field in ("mode", "quality"):
            with self.subTest(field=field):
                self.assertIn(f'<label for="{field}">'.encode(), page)
                self.assertIn(f'<select id="{field}" name="{field}"'.encode(), page)
        self.assertIn(b'<option value="video" selected>', page)
        self.assertIn(b'<option value="audio">', page)
        self.assertIn(b'<option value="2160" selected>', page)
        for resolution in ("1440", "1080", "720", "480", "360"):
            self.assertIn(f'<option value="{resolution}">'.encode(), page)

    def test_missing_and_plain_text_url_leave_progress_and_worker_untouched(self):
        before = self.state.copy()
        for data in ({}, {"url": "  "}, {"url": "just a title"}):
            with self.subTest(data=data):
                response = self.client.post("/", data=data)
                self.assertEqual(response.status_code, 400)
                self.assertIn(b"Enter a complete HTTP or HTTPS media URL", response.data)
                self.assertIn(b'aria-invalid="true"', response.data)
                self.assertEqual(self.client.get("/progress").json, before)
                self.assertFalse(self.lock.locked())
        self.thread.assert_not_called()

    def test_invalid_mode_and_quality_do_not_start_worker(self):
        for key, value, message in (
            ("mode", "other", b"Choose Video or Audio"),
            ("quality", "1081", b"Choose a listed video quality"),
        ):
            with self.subTest(field=key):
                response = self.client.post("/", data={"url": "https://media.invalid/sample", key: value})
                self.assertEqual(response.status_code, 400)
                self.assertIn(message, response.data)
                self.assertIn(b'value="https://media.invalid/sample"', response.data)
        self.thread.assert_not_called()
        self.assertFalse(self.lock.locked())

    def test_url_error_preserves_supported_form_options(self):
        response = self.client.post("/", data={"url": "sample", "mode": "audio", "quality": "480", "subs": "on"})
        self.assertEqual(response.status_code, 400)
        self.assertIn(b'<option value="audio" selected>', response.data)
        self.assertIn(b'<option value="480" selected>', response.data)
        self.assertIn(b'id="subs" name="subs" checked', response.data)

    def test_missing_audio_tools_leave_form_and_progress_unchanged(self):
        before = self.state.copy()
        for available in (set(), {"ffmpeg"}, {"ffprobe"}):
            with self.subTest(available=available), patch.object(
                app.shutil, "which", side_effect=lambda name: name if name in available else None,
            ):
                response = self.client.post("/", data={"url": "https://media.invalid/sample", "mode": "audio"})
                self.assertEqual(response.status_code, 503)
                self.assertIn(b"MP3 conversion needs FFmpeg and ffprobe", response.data)
                self.assertIn(b'<option value="audio" selected>', response.data)
                self.assertIn(b'value="https://media.invalid/sample"', response.data)
                self.assertEqual(self.client.get("/progress").json, before)
        self.thread.assert_not_called()
        self.assertFalse(self.lock.locked())

    def test_video_remains_available_without_audio_tools(self):
        with patch.object(app.shutil, "which", return_value=None):
            response = self.client.post("/", data={"url": "https://media.invalid/sample", "mode": "video"})
        self.assertEqual(response.status_code, 303)
        self.thread.return_value.start.assert_called_once()

    def test_valid_audio_options_are_forwarded_with_trimmed_url(self):
        with patch.object(app.shutil, "which", side_effect=lambda name: name):
            response = self.client.post("/", data={
                "url": "  https://media.invalid/sample  ", "mode": "audio", "quality": "480", "subs": "on",
            })
        self.assertEqual(response.status_code, 303)
        self.assertEqual(self.thread.call_args.kwargs["args"], (
            "https://media.invalid/sample", "480", True, "audio",
        ))
        self.thread.return_value.start.assert_called_once()
