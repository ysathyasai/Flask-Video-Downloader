import os
import runpy
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask

sys.modules.setdefault("yt_dlp", types.ModuleType("yt_dlp"))


class LocalStartup(unittest.TestCase):
    def start(self, settings):
        with (
            patch.dict(os.environ, settings, clear=True),
            patch.object(Flask, "run") as run,
            patch("os.makedirs"),
            patch("os.path.exists", return_value=False),
        ):
            runpy.run_path("app.py", run_name="__main__")
        return run

    def test_python_entry_point_listens_only_on_localhost_by_default(self):
        self.start({}).assert_called_once_with(host="127.0.0.1", port=5000, debug=False)

    def test_container_entry_point_can_set_its_internal_listener(self):
        self.start({"DOWNLOADER_BIND_HOST": "0.0.0.0"}).assert_called_once_with(
            host="0.0.0.0", port=5000, debug=False,
        )

    def test_docker_exposes_port_inside_container_and_maps_it_to_host_loopback(self):
        self.assertIn("ENV DOWNLOADER_BIND_HOST=0.0.0.0", Path("Dockerfile").read_text())
        self.assertRegex(Path("compose.yaml").read_text(), r'(?m)^\s+- "127\.0\.0\.1:5000:5000"$')
