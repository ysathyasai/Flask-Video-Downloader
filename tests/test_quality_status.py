import sys
import types
import unittest
from unittest.mock import Mock, patch

sys.modules.setdefault("yt_dlp", types.ModuleType("yt_dlp"))
import app


class QualityStatus(unittest.TestCase):
    def test_video_worker_describes_automatic_format_without_resolution(self):
        state = {}
        selecting = []

        def extract_info(url, *, download):
            if download:
                selecting.append(state.copy())
            return {"title": "Synthetic clip", "formats": []}

        downloader = Mock()
        downloader.__enter__ = Mock(return_value=types.SimpleNamespace(extract_info=extract_info))
        downloader.__exit__ = Mock(return_value=False)

        with (
            patch.object(app, "progress", state),
            patch.object(app, "last_video_filename", None),
            patch.object(app, "download_lock", Mock()),
            patch.object(app, "get_effective_cookies_path", return_value=None),
            patch.object(app.os, "makedirs"),
            patch.object(app.shutil, "which", return_value=None),
            patch.object(app.yt_dlp, "YoutubeDL", return_value=downloader, create=True),
            patch.object(app, "downloaded_files", return_value=["synthetic.mp4"]),
        ):
            app.download_video("https://media.invalid/sample", "720", False)
        self.assertEqual(selecting[0]["quality_used"], "best")
        self.assertEqual(selecting[0]["status"], "Selecting video quality automatically.")
        self.assertTrue(state["done"])
