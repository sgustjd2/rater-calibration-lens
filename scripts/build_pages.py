"""GitHub Pages용 정적 사이트를 site/에 만든다. 서버 없이 브라우저 Python(Pyodide)으로 분석한다.

  site/index.html          소개 페이지 (검색 노출)
  site/app/index.html      업무 앱 (data-mode="static", noindex) + pyapi.js
  site/app/py/*.py         브라우저에서 실행할 분석 코드 (서버와 같은 파일)
  site/api/*.csv|json      정적 내려받기·분석 근거

사용: python scripts/build_pages.py   (SITE_URL 환경변수가 있으면 sitemap·robots에 절대 주소를 쓴다)
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.demo import generate  # noqa: E402

STATIC = ROOT / "app" / "static"
OUT = ROOT / "site"


def _sub(text: str, pairs: list[tuple[str, str]]) -> str:
    for a, b in pairs:
        if a not in text:
            raise SystemExit(f"빌드 실패: 바꿀 문자열을 찾지 못함 {a!r}")
        text = text.replace(a, b)
    return text


def build(out: Path = OUT, site_url: str = "") -> Path:
    if out.exists():
        shutil.rmtree(out)
    (out / "app" / "py").mkdir(parents=True)
    (out / "api").mkdir()

    # 소개 페이지: 절대 경로 → 상대 경로 (프로젝트 페이지는 /<저장소>/ 아래에 열림)
    landing = (STATIC / "landing.html").read_text(encoding="utf-8")
    landing = _sub(landing, [('href="/app#', 'href="app/#'), ('href="/landing.css"', 'href="landing.css"'), ('src="/story.js"', 'src="story.js"'),
                             ('"/assets/', '"assets/'), ('href="/favicon.svg"', 'href="favicon.svg"'),
                             ('src="/favicon.svg"', 'src="favicon.svg"'), ('href="/api/', 'href="api/'), ('href="/"', 'href="./"')])
    if site_url:
        landing = landing.replace('content="assets/og.jpg"', f'content="{site_url}assets/og.jpg"')
        landing = landing.replace("</title>", f'</title>\n<link rel="canonical" href="{site_url}">', 1)
    (out / "index.html").write_text(landing, encoding="utf-8")
    shutil.copy(STATIC / "landing.css", out / "landing.css")
    shutil.copy(STATIC / "story.js", out / "story.js")
    shutil.copy(STATIC / "favicon.svg", out / "favicon.svg")
    shutil.copytree(STATIC / "assets", out / "assets")

    # 업무 앱
    app_html = (STATIC / "index.html").read_text(encoding="utf-8")
    app_html = _sub(app_html, [('<html lang="ko">', '<html lang="ko" data-mode="static">'),
                               ('<a class="logo" href="/"', '<a class="logo" href="../"'),
                               ('href="/api/template.csv"', 'href="../api/template.csv"'),
                               ('href="/api/demo.csv"', 'href="../api/demo.csv"'),
                               ('<script src="app.js"', '<script src="pyapi.js"></script>\n<script src="app.js"')])
    (out / "app" / "index.html").write_text(app_html, encoding="utf-8")
    for f in ("app.css", "app.js", "pyapi.js", "favicon.svg"):
        shutil.copy(STATIC / f, out / "app" / f)
    (out / "app" / "py" / "__init__.py").write_text("", encoding="utf-8")
    for f in ("analysis.py", "demo.py", "pybridge.py"):
        shutil.copy(ROOT / "app" / f, out / "app" / "py" / f)

    # 정적 API 파일
    generate(n=50, seed=1)[0].to_csv(out / "api" / "template.csv", index=False, encoding="utf-8-sig")
    generate()[0].to_csv(out / "api" / "demo.csv", index=False, encoding="utf-8-sig")
    shutil.copy(ROOT / "data" / "evidence.json", out / "api" / "evidence.json")

    # 검색: 앱은 noindex 메타로 제외(막지 않음), 소개 페이지만 sitemap
    robots = ["User-agent: *", "Allow: /"]
    if site_url:
        robots.append(f"Sitemap: {site_url}sitemap.xml")
        (out / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            f"<url><loc>{site_url}</loc><changefreq>monthly</changefreq></url></urlset>\n", encoding="utf-8")
    (out / "robots.txt").write_text("\n".join(robots) + "\n", encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")  # 밑줄 파일(__init__.py)을 Jekyll이 숨기지 않게
    return out


if __name__ == "__main__":
    url = os.environ.get("SITE_URL", "")
    if url and not url.endswith("/"):
        url += "/"
    print("built", build(site_url=url))
