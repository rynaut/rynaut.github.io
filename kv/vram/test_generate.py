import json
import re
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate  # noqa: E402

BANNED_WORD_RE = re.compile(r"\b(testing|tests|test|verification|verify|audit|compliance)\b", re.IGNORECASE)
TAG_RE = re.compile(r"<[^>]+>")
SCRIPT_RE = re.compile(r"<script\b.*?</script>|<style\b.*?</style>", re.DOTALL | re.IGNORECASE)


def visible_text(html_doc: str) -> str:
    stripped = SCRIPT_RE.sub(" ", html_doc)
    stripped = TAG_RE.sub(" ", stripped)
    return re.sub(r"\s+", " ", stripped).strip()


class VramPagesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.models, cls.params, cls.meas_by_model, _ = generate.load_atlas(generate.DEFAULT_ATLAS)
        cls.slugs = [p.name for p in sorted(HERE.iterdir()) if p.is_dir() and (p / "index.html").exists()]

    def test_exactly_88_pages_and_sitemap_valid(self) -> None:
        self.assertEqual(len(self.models), 88)
        self.assertEqual(len(self.slugs), 88)
        self.assertTrue((HERE / "index.html").exists())
        sm_path = HERE / "sitemap.xml"
        self.assertTrue(sm_path.exists())
        root = ET.fromstring(sm_path.read_text(encoding="utf-8"))
        locs = [el.text for el in root.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
        self.assertEqual(len(locs), 89)
        self.assertEqual(len(set(locs)), 89)

        root_sm = ET.fromstring((HERE.parent.parent / "sitemap.xml").read_text(encoding="utf-8"))
        root_locs = [el.text for el in root_sm.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
        self.assertIn("https://rynaut.github.io/kv/vram/", root_locs)

    def test_no_duplicate_titles_or_canonicals_and_content_quality(self) -> None:
        titles: set[str] = set()
        canonicals: set[str] = set()
        measured_ids = set(self.meas_by_model.keys())
        self.assertEqual(len(measured_ids), 5)

        slug_map = generate.assign_unique_slugs(self.models)
        slug_to_model = {v: m for m in self.models for v in [slug_map[m["id"]]]}

        for slug in self.slugs:
            html_doc = (HERE / slug / "index.html").read_text(encoding="utf-8")
            t_m = re.search(r"<title>(.*?)</title>", html_doc, re.DOTALL)
            c_m = re.search(r'<link rel="canonical" href="(.*?)"', html_doc)
            self.assertIsNotNone(t_m, slug)
            self.assertIsNotNone(c_m, slug)
            title = t_m.group(1)
            canon = c_m.group(1)
            self.assertNotIn(title, titles, f"Duplicate title: {title}")
            self.assertNotIn(canon, canonicals, f"Duplicate canonical: {canon}")
            titles.add(title)
            canonicals.add(canon)

            # >= 150 words real visible content
            vis = visible_text(html_doc)
            words = vis.split()
            self.assertGreaterEqual(len(words), 150, f"{slug} too short: {len(words)} words")

            # Required footer/legal/FAQ/links
            self.assertIn(generate.TRADEMARK, html_doc, slug)
            self.assertIn(generate.PRIVACY, html_doc, slug)
            self.assertIn('<p id="privacy-line">', html_doc, slug)
            self.assertIn("../../fit/", html_doc, slug)

            ld_m = re.search(r'<script type="application/ld\+json">(.*?)</script>', html_doc, re.DOTALL)
            self.assertIsNotNone(ld_m, slug)
            ld = json.loads(ld_m.group(1))
            self.assertEqual(ld["@type"], "FAQPage")
            self.assertEqual(len(ld["mainEntity"]), 3)

            # Zero banned public words
            self.assertIsNone(BANNED_WORD_RE.search(vis), f"Banned word on {slug}")

            # Unmeasured models must never claim 'measured'; measured models must include measured table; unmeasured MLA gives No verdict
            m = slug_to_model[slug]
            if m["id"] in measured_ids:
                self.assertIn("Measured 6 GB laptop GPU runs", html_doc, slug)
            else:
                self.assertNotIn("measured", html_doc.lower(), f"Unmeasured model claims 'measured': {slug}")
                if m.get("attention") == "mla":
                    self.assertIn("No verdict", html_doc, slug)
                    self.assertIn("without a fit verdict", html_doc, slug)

        hub_vis = visible_text((HERE / "index.html").read_text(encoding="utf-8"))
        self.assertIsNone(BANNED_WORD_RE.search(hub_vis))


if __name__ == "__main__":
    unittest.main(verbosity=2)
