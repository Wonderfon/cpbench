"""Refresh the release label and the ready-to-host docs/ site. Run before export."""
import html
import re
import shutil
from pathlib import Path

# ---- CONFIG ----
CONFIG = {
    "version": "v2.0 · November 2026",
    "repository": "Code: this repository",
    "repository_url": "https://github.com/Wonderfon/cpbench",
    "repository_label": "GitHub repo ↗",
    "title": "CP Bench",
    "favicon_name": "favicon.ico",
    "favicon_href": "favicon.ico",
    "favicon_source": "docs/favicon.ico",
    "overview_summary": "Benchmark overview and key results",
    "overview_collapsed": True,
    "twin_url": "https://cpbench.lab.boslis.com/twin/",
    "site_url": "https://wonderfon.github.io/cpbench/",
}
# ---- END CONFIG ----

ROOT = Path(__file__).resolve().parents[1]


def _replace_one(pattern, replacement, text, name, flags=0):
    result, count = re.subn(pattern, replacement, text, count=1, flags=flags)
    if count != 1:
        raise ValueError(f"expected one {name}, found {count}")
    return result


def _sync_intro(page):
    pattern = (r'(?P<head><h1 id="question">.*?</h1>\n)'
               r'(?P<intro><details class="tech" id="intro-details">.*?</details>'
               r'|<p class="why">.*?<p class="lede">.*?</p>)'
               r'(?P<tail>\n<p class="facts" id="facts">)')
    match = re.search(pattern, page, re.S)
    if not match:
        raise ValueError("expected the three overview paragraphs after the question heading")
    intro = match.group("intro")
    if intro.startswith("<details"):
        intro = re.sub(r'\A<details[^>]*>\n<summary>.*?</summary>\n', "", intro,
                       count=1, flags=re.S)
        intro = re.sub(r'\n</details>\Z', "", intro, count=1)
    intro = intro.strip()
    if CONFIG["overview_collapsed"]:
        intro = (f'<details class="tech" id="intro-details">\n'
                 f'<summary>{html.escape(CONFIG["overview_summary"])}</summary>\n'
                 f'{intro}\n</details>')
    return page[:match.start()] + match.group("head") + intro + match.group("tail") + page[match.end():]


def render(page):
    page = _replace_one(r'<title>.*?</title>',
                        f'<title>{html.escape(CONFIG["title"])}</title>', page, "page title")
    icon = (f'<link rel="icon" type="image/x-icon" '
            f'href="{html.escape(CONFIG["favicon_href"], quote=True)}">')
    page = _replace_one(r'<link rel="icon"[^>]*>', icon, page, "favicon link")
    repo_url = html.escape(CONFIG["repository_url"], quote=True)
    repo_label = html.escape(CONFIG["repository_label"])
    release = (f'<p id="release" class="eyebrow">{html.escape(CONFIG["version"])} · '
               f'<a href="{repo_url}" target="_blank" rel="noopener">{repo_label}</a></p>')
    page = _replace_one(r'<p id="release"[^>]*>.*?</p>', release, page,
                        "release label", re.S)
    page = _sync_intro(page)

    twin_start = page.find('<h2 id="twin">')
    twin_end = page.find('<div class="about">', twin_start)
    if twin_start < 0 or twin_end < 0:
        raise ValueError("expected the interactive twin section before About")
    section = page[twin_start:twin_end]
    url = html.escape(CONFIG["twin_url"], quote=True)
    section = _replace_one(r'(?<=<a class="btn" href=")[^"]+', url, section,
                           "twin link", re.S)
    section = _replace_one(r'(<iframe[^>]*\bsrc=")[^"]+', rf'\g<1>{url}', section,
                           "twin iframe", re.S)
    return page[:twin_start] + section + page[twin_end:]


def build(root=ROOT):
    page = render((root / "results/results.html").read_text(encoding="utf-8"))
    (root / "results/results.html").write_text(page, encoding="utf-8")
    (root / "docs/index.html").write_text(page, encoding="utf-8")
    shutil.copyfile(root / CONFIG["favicon_source"],
                    root / "results" / CONFIG["favicon_name"])
    (root / "docs/.nojekyll").touch()
    for name in ("scripted_baselines.md", "scripted_baselines.jsonl"):
        (root / "docs" / name).write_bytes((root / "results" / name).read_bytes())
    readme = (root / "README.md").read_text(encoding="utf-8")
    label = f'{CONFIG["version"]} · {CONFIG["repository"]}'
    readme = re.sub(r'<!-- release -->.*?<!-- /release -->',
                    f'<!-- release -->\n{label}\n\nResults: <{CONFIG["site_url"]}>\n<!-- /release -->',
                    readme, count=1, flags=re.S)
    (root / "README.md").write_text(readme, encoding="utf-8")
    print(f'{CONFIG["version"]}: docs/ ready for static hosting')


if __name__ == "__main__":
    build()
