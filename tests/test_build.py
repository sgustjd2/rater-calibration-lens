"""GitHub Pages 정적 빌드: 상대 경로만 쓰고 필요한 파일이 다 있는지."""
import importlib.util
import re
from pathlib import Path

spec = importlib.util.spec_from_file_location("build_pages", Path(__file__).resolve().parents[1] / "scripts" / "build_pages.py")
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)


def test_static_build(tmp_path):
    out = bp.build(tmp_path / "site", "https://example.github.io/repo/")
    for f in ["index.html", "landing.css", "story.js", "favicon.svg", ".nojekyll", "robots.txt", "sitemap.xml",
              "app/index.html", "app/app.js", "app/pyapi.js", "app/py/__init__.py", "app/py/analysis.py",
              "app/py/pybridge.py", "app/py/demo.py", "api/template.csv", "api/demo.csv", "api/evidence.json", "assets/hero.webp"]:
        assert (out / f).exists(), f
    for page in ["index.html", "app/index.html"]:
        html = (out / page).read_text(encoding="utf-8")
        assert not re.search(r'(href|src)="/(?!/)', html), f"{page}에 절대 경로가 남음"
    app_html = (out / "app/index.html").read_text(encoding="utf-8")
    assert 'data-mode="static"' in app_html and app_html.index("pyapi.js") < app_html.index('src="app.js"')
    landing = (out / "index.html").read_text(encoding="utf-8")
    assert 'content="https://example.github.io/repo/assets/og.jpg"' in landing and 'rel="canonical"' in landing
    assert "performance_true" not in (out / "app/py/analysis.py").read_text(encoding="utf-8")
