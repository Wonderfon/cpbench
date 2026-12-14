"""The published static page and the local results copy stay aligned."""
import hashlib
import json
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from tools.build_pages import CONFIG

ROOT = Path(__file__).resolve().parents[1]


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls, self.ids, self.tags, self.elements = [], set(), set(), []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.add(tag)
        self.ids.add(attrs.get("id"))
        self.elements.append((tag, attrs))
        self.urls.extend(attrs[k] for k in ("href", "src") if k in attrs)


class PagesTests(unittest.TestCase):
    def test_release_keeps_scores_and_public_package_scope(self):
        page = (ROOT / "docs/index.html").read_text(encoding="utf-8")
        data = re.search(r'<script id="data" type="application/json">(.*?)</script>', page, re.S)[1]
        self.assertEqual(hashlib.sha256(data.encode("utf-8")).hexdigest(),
                         "4b2abdbd4e5c1bf355b8db48084e953dbf0bd7229c5c12e306c82214401746c1")
        self.assertIn('How do mainstream AI agents perform on fault triage in a real production line?', page)
        self.assertIn(CONFIG["version"].split(" · ")[0],
                      (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").split("\n## ")[1])
        manifest = json.loads((ROOT / "EXPORT_MANIFEST.json").read_text(encoding="utf-8"))
        for entry in manifest["files"]:
            with self.subTest(path=entry["path"]):
                self.assertNotIn(entry["path"].split("/")[0], ("twin", "deploy"))
                blob = (ROOT / entry["path"]).read_bytes()
                self.assertEqual(hashlib.sha256(blob).hexdigest(), entry["sha256"])
                self.assertEqual(len(blob), entry["bytes"])

    def test_static_copy_matches_the_published_page_contract(self):
        page = (ROOT / "results/results.html").read_text(encoding="utf-8")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertEqual(page, (ROOT / "docs/index.html").read_text(encoding="utf-8"))
        self.assertIn(f'<title>{CONFIG["title"]}</title>', page)
        self.assertIn(f'href="{CONFIG["favicon_href"]}"', page)
        for rel in ("docs", "results"):
            self.assertTrue((ROOT / rel / CONFIG["favicon_name"]).is_file())
        self.assertIn(f'href="{CONFIG["repository_url"]}"', page)
        self.assertIn(f'<summary>{CONFIG["overview_summary"]}</summary>', page)
        intro = re.search(r'<details class="tech" id="intro-details">(.*?)</details>', page, re.S)
        self.assertIsNotNone(intro)
        self.assertNotRegex(intro.group(0).split(">", 1)[0], r"\bopen\b")
        for marker in ('class="why"', 'id="answer"', 'class="lede"'):
            self.assertIn(marker, intro.group(1))
        self.assertIn(CONFIG["repository"], readme)
        self.assertNotIn(CONFIG["repository_url"], readme)
        self.assertTrue((ROOT / "docs/.nojekyll").exists())

    def test_links_resolve_and_twin_is_the_only_embedded_remote_page(self):
        for rel in ("docs/index.html", "results/results.html"):
            parser = Links()
            parser.feed((ROOT / rel).read_text(encoding="utf-8"))
            self.assertNotIn("form", parser.tags)
            frames = [attrs for tag, attrs in parser.elements if tag == "iframe"]
            self.assertEqual(len(frames), 1)
            self.assertEqual(frames[0].get("src"), CONFIG["twin_url"])
            self.assertTrue(frames[0]["src"].startswith("https://"))
            for url in parser.urls:
                with self.subTest(page=rel, url=url):
                    parts = urlsplit(url)
                    if parts.scheme:
                        continue
                    self.assertFalse(parts.netloc or parts.path.startswith("/"))
                    if parts.path:
                        self.assertTrue((ROOT / rel).parent.joinpath(unquote(parts.path)).is_file())
                    elif parts.fragment:
                        self.assertIn(parts.fragment, parser.ids)
        self.assertEqual((ROOT / "docs/scripted_baselines.md").read_bytes(),
                         (ROOT / "results/scripted_baselines.md").read_bytes())


if __name__ == "__main__":
    unittest.main()
