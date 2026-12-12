import sys
import types
import unittest
from unittest.mock import patch

sys.modules.setdefault("yt_dlp", types.ModuleType("yt_dlp"))
import app


class DownloadTelemetry(unittest.TestCase):
    def setUp(self):
        self.state = {"status": "Starting...", "percent": 0, "done": False, "error": ""}
        self.enterContext(patch.object(app, "progress", self.state))
        self.client = app.app.test_client()

    def test_invalid_formatted_percentage_falls_back_to_numeric_percentage(self):
        app.download_hook({"status": "downloading", "_percent_str": "unknown", "percent": 27.5})
        self.assertEqual(self.client.get("/progress").json["percent"], 27)

    def test_invalid_telemetry_falls_back_to_bytes_without_marking_done(self):
        app.download_hook({
            "status": "downloading", "_percent_str": "nan%", "speed": "unknown",
            "eta": float("inf"), "downloaded_bytes": 25, "total_bytes_estimate": 100,
        })
        result = self.client.get("/progress").json
        self.assertEqual(result["percent"], 25)
        self.assertEqual(result["status"], "Downloading... 25%")
        self.assertFalse(result["done"])

    def test_missing_metrics_keep_previous_progress_until_processing(self):
        app.download_hook({"status": "downloading", "percent": 32})
        app.download_hook({"status": "downloading", "total_bytes": 0})
        self.assertEqual(self.client.get("/progress").json["percent"], 32)
        app.download_hook({"status": "finished"})
        self.assertEqual(self.client.get("/progress").json, {
            "status": "Processing file...", "percent": 100, "done": False, "error": "",
        })

    def test_valid_metrics_are_bounded_and_displayed(self):
        app.download_hook({"status": "downloading", "percent": 103, "speed": 2048, "eta": 4.7})
        result = self.client.get("/progress").json
        self.assertEqual(result["percent"], 100)
        self.assertEqual(result["status"], "Downloading... 100% · 2.0 KB/s · ETA 4s")
        self.assertFalse(result["done"])
