import os
import sys
import tempfile
import threading
import types
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

sys.modules.setdefault("yt_dlp", types.ModuleType("yt_dlp"))
import app


class OutputIdentity(unittest.TestCase):
    def run_playlist(self, mode, identities, extension, *, have_ffmpeg=True):
        entries = [
            {"title": "Same title", "extractor_key": provider, "id": identifier,
             "ext": extension[1:] if mode == "video" else "source",
             "formats": [], "body": str(index).encode()}
            for index, (provider, identifier) in enumerate(identities, 1)
        ]
        metadata = {"_type": "playlist", "entries": entries}
        state = {"status": "Starting...", "percent": 0, "done": False, "error": ""}
        lock = threading.Lock()
        lock.acquire()

        @contextmanager
        def fake_downloader(opts):
            if mode == "video" and not have_ffmpeg:
                self.assertNotIn("merge_output_format", opts)

            def prepare_filename(entry):
                return opts["outtmpl"] % entry

            def extract_info(url, *, download):
                if download:
                    for entry in entries:
                        stem, _ = os.path.splitext(prepare_filename(entry))
                        Path(stem + extension).write_bytes(entry["body"])
                return metadata

            yield types.SimpleNamespace(extract_info=extract_info, prepare_filename=prepare_filename)

        with (
            tempfile.TemporaryDirectory() as root,
            patch.object(app, "DOWNLOADS_DIR", root),
            patch.object(app, "progress", state),
            patch.object(app, "last_video_filename", None),
            patch.object(app, "download_lock", lock),
            patch.object(app, "get_effective_cookies_path", return_value=None),
            patch.object(app.shutil, "which", return_value="/fixture/tool" if have_ffmpeg else None),
            patch.object(app.yt_dlp, "YoutubeDL", side_effect=fake_downloader, create=True),
        ):
            app.download_video("https://media.invalid/playlist", "720", False, mode)
            self.assertFalse(lock.locked())
            client = app.app.test_client()
            status = client.get("/progress").json
            self.assertTrue(status["done"])
            self.assertEqual(status["error"], "")
            self.assertEqual(status["filenames"], [
                f"Same title [{provider}-{identifier}]{extension}" for provider, identifier in identities
            ])
            for index, name in enumerate(status["filenames"], 1):
                response = client.get("/download/" + name)
                try:
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.data, str(index).encode())
                finally:
                    response.close()

    def test_same_title_video_items_with_distinct_ids_keep_both_outputs(self):
        self.run_playlist("video", [("Fixture", "one"), ("Fixture", "two")], ".mp4")

    def test_same_title_audio_items_from_distinct_sources_keep_both_outputs(self):
        self.run_playlist("audio", [("First", "same"), ("Second", "same")], ".mp3")

    def test_completed_webm_video_is_served_without_ffmpeg(self):
        self.run_playlist("video", [("Fixture", "webm")], ".webm", have_ffmpeg=False)
