import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.modules.setdefault("yt_dlp", types.ModuleType("yt_dlp"))
import app


class ResultEnumeration(unittest.TestCase):
    def setUp(self):
        dir_ = tempfile.TemporaryDirectory()
        self.addCleanup(dir_.cleanup)
        self.root = Path(dir_.name)
        self.downloader = types.SimpleNamespace(
            prepare_filename=lambda entry: str(self.root / (entry["name"] + ".source"))
        )

    def test_duplicate_playlist_entries_publish_one_file_in_first_seen_order(self):
        for name in ("second.mp4", "first.mp4"):
            (self.root / name).write_bytes(b"fixture")
        info = {"_type": "playlist", "entries": [
            {"name": "second"}, None, {"name": "first"}, {"name": "second"},
            {"name": "missing"}, {"name": "first"},
        ]}
        files = app.downloaded_files(info, self.downloader, ".mp4")
        self.assertEqual([Path(file).name for file in files], ["second.mp4", "first.mp4"])

    def test_output_directory_is_not_announced_as_a_download(self):
        (self.root / "not-an-output.mp3").mkdir()
        self.assertEqual(app.downloaded_files({"name": "not-an-output"}, self.downloader, ".mp3"), [])

    def test_single_audio_uses_the_converted_filename(self):
        (self.root / "song.source").write_bytes(b"source fixture")
        self.assertEqual(app.downloaded_files({"name": "song"}, self.downloader, ".mp3"), [])
        output = self.root / "song.mp3"
        output.write_bytes(b"audio fixture")
        self.assertEqual(app.downloaded_files({"name": "song"}, self.downloader, ".mp3"), [str(output)])
