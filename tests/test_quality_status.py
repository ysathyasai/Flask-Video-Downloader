import sys
import types
import unittest
from unittest.mock import Mock, patch

sys.modules.setdefault("yt_dlp", types.ModuleType("yt_dlp"))
import app


class QualityStatus(unittest.TestCase):
    def run_worker(self, quality, formats, *, ffmpeg=False):
        state = {}
        selecting = []

        def extract_info(url, *, download):
            if download:
                selecting.append(state.copy())
            return {"title": "Synthetic clip", "formats": formats}

        downloader = Mock()
        downloader.__enter__ = Mock(return_value=types.SimpleNamespace(extract_info=extract_info))
        downloader.__exit__ = Mock(return_value=False)

        with (
            patch.object(app, "progress", state),
            patch.object(app, "last_video_filename", None),
            patch.object(app, "download_lock", Mock()),
            patch.object(app, "get_effective_cookies_path", return_value=None),
            patch.object(app.os, "makedirs"),
            patch.object(app.shutil, "which", return_value="/fixture/tool" if ffmpeg else None),
            patch.object(app.yt_dlp, "YoutubeDL", return_value=downloader, create=True) as factory,
            patch.object(app, "downloaded_files", return_value=["synthetic.mp4"]),
        ):
            app.download_video("https://media.invalid/sample", quality, False)
        self.assertTrue(state["done"])
        self.assertEqual(state["error"], "")
        return selecting[0], factory.call_args.args[0]["format"]

    def test_video_worker_describes_automatic_format_without_resolution(self):
        state, selector = self.run_worker("720", [])
        self.assertEqual(state["quality_used"], "best")
        self.assertEqual(state["status"], "Selecting video quality automatically.")
        self.assertEqual(selector, "best")

    def test_video_uses_nearest_higher_when_requested_resolution_is_unavailable(self):
        state, selector = self.run_worker("360", [{"height": 2160}, {"height": 480}, {"height": 1080}], ffmpeg=True)
        self.assertEqual(state["quality_used"], "480")
        self.assertEqual(selector, "bestvideo[height<=480]+bestaudio/best[height<=480]")

    def test_without_ffmpeg_only_combined_formats_influence_video_resolution(self):
        state, selector = self.run_worker("480", [
            {"height": 360, "vcodec": "h264", "acodec": "none"},
            {"height": 480, "vcodec": "none", "acodec": "aac"},
            {"height": 720, "vcodec": "h264", "acodec": "aac"},
            {"height": 1080, "vcodec": "h264", "acodec": "aac"},
        ])
        self.assertEqual(state["quality_used"], "720")
        self.assertEqual(selector, "best[height<=720]")

    def test_video_prefers_highest_height_at_or_below_requested(self):
        state, selector = self.run_worker("720", [{"height": 480}, {"height": 360}, {"height": 1080}])
        self.assertEqual(state["quality_used"], "480")
        self.assertEqual(selector, "best[height<=480]")

