from pathlib import Path
import shutil
import subprocess
import sys
import types
import unittest

sys.modules.setdefault("yt_dlp", types.ModuleType("yt_dlp"))
import app

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).with_name("reduced_motion_fixture.cjs")


class ReducedMotion(unittest.TestCase):
    def test_both_pages_load_shared_reduced_motion_style(self):
        with app.app.test_request_context():
            for page in ("index.html", "progress.html"):
                with self.subTest(page=page):
                    html = app.render_template(page, quality_options={}, errors={})
                    self.assertIn('href="/static/reduced-motion.css"', html)
                    self.assertLess(html.index("</style>"), html.index("/static/reduced-motion.css"))
        response = app.app.test_client().get("/static/reduced-motion.css")
        try:
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"prefers-reduced-motion: reduce", response.data)
            self.assertIn(b"animation: none", response.data)
            self.assertIn(b"transition: none", response.data)
        finally:
            response.close()

    @unittest.skipUnless(shutil.which("node"), "Node.js is required for progress-script tests")
    def test_decorative_elements_are_skipped_for_reduced_motion(self):
        result = subprocess.run(
            ["node", str(FIXTURE)], cwd=ROOT, capture_output=True, text=True, timeout=8,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
