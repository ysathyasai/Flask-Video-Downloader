import sys
import types
import unittest

sys.modules.setdefault("yt_dlp", types.ModuleType("yt_dlp"))
import app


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

    def test_star_generation_checks_reduced_motion_on_both_pages(self):
        with app.app.test_request_context():
            for page in ("index.html", "progress.html"):
                with self.subTest(page=page):
                    html = app.render_template(page, quality_options={}, errors={})
                    self.assertIn('id="starContainer" aria-hidden="true"', html)
                    self.assertRegex(
                        html, r"if\(!window\.matchMedia\?\.\('\(prefers-reduced-motion: reduce\)'\)"
                              r"\.matches\)\{\s+const starContainer",
                    )
