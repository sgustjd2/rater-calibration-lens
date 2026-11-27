"""FastAPI 진입점. 업로드 파일은 메모리에서만 읽고 저장하지 않는다 (prd.md 4절)."""
import json
import mimetypes
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, File, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import pybridge
from app.demo import generate

ROOT = Path(__file__).resolve().parent
mimetypes.add_type("image/webp", ".webp")  # Windows 기본 표에 없어 octet-stream으로 나가는 것 방지

app = FastAPI(title="Rater Calibration Lens")


@app.middleware("http")
async def no_stale_static(request, call_next):
    """정적 파일은 매번 재검증 (ETag) — 시연 중 예전 JS/CSS가 캐시에서 뜨는 것 방지."""
    resp = await call_next(request)
    if not request.url.path.startswith("/api"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


def _respond(result: tuple[int, dict]):
    status, body = result
    return body if status == 200 else JSONResponse(body, status_code=status)


# 요청 처리 본체는 app/pybridge.py — 브라우저(Pyodide) 배포판과 같은 코드
@app.get("/api/demo")
def demo():
    return _respond(pybridge.demo())


class Rows(BaseModel):
    rows: list[dict] = Field(max_length=pybridge.MAX_ROWS)


@app.post("/api/analyze/rows")
def analyze_rows(body: Rows):
    """화면에서 평가 점수를 입력·수정한 뒤 다시 보정한다. 메모리에서만 처리."""
    return _respond(pybridge.analyze_rows(body.rows))


@app.post("/api/analyze")
def analyze(file: UploadFile = File(...)):
    return _respond(pybridge.analyze_file(file.filename or "", file.file.read(pybridge.MAX_BYTES + 1)))


@app.get("/api/evidence")
def evidence():
    return json.loads((ROOT.parent / "data" / "evidence.json").read_text(encoding="utf-8"))


def _csv(df: pd.DataFrame, filename: str) -> Response:
    return Response(df.to_csv(index=False).encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


@app.get("/api/template.csv")
def template():
    return _csv(generate(n=50, seed=1)[0], "rating_template.csv")


@app.get("/api/demo.csv")
def demo_csv():
    """데모와 같은 가상 데이터셋 500명 (교수 피드백: 가상데이터 생성)."""
    return _csv(generate()[0], "synthetic_ratings_500.csv")


# 공개 소개 페이지(/)는 검색에 노출, 업무 앱(/app)은 noindex. 내용 없는 앱 화면 대신 소개 페이지가 검색 결과에 걸리게 한다.
@app.get("/", include_in_schema=False)
def landing():
    return FileResponse(ROOT / "static" / "landing.html", media_type="text/html")


@app.get("/app", include_in_schema=False)
def app_page():
    # 업무 화면은 검색 제외. robots.txt로 막지 않고 헤더·메타로 알린다 (막으면 noindex를 못 읽음)
    return FileResponse(ROOT / "static" / "index.html", media_type="text/html", headers={"X-Robots-Tag": "noindex, nofollow"})


@app.get("/landing.html", include_in_schema=False)
def landing_dup():
    return RedirectResponse("/", status_code=301)  # 같은 내용 두 주소 색인 방지


@app.get("/index.html", include_in_schema=False)
def app_dup():
    return RedirectResponse("/app", status_code=301)


@app.get("/app/", include_in_schema=False)
def app_slash():
    return RedirectResponse("/app", status_code=308)  # 상대 경로 자산(app.css)이 /app/ 아래로 가지 않게


@app.get("/robots.txt", include_in_schema=False)
def robots(request: Request):
    base = str(request.base_url).rstrip("/")
    lines = ["User-agent: *", "Allow: /", "Disallow: /api/", f"Sitemap: {base}/sitemap.xml"]
    return PlainTextResponse("\n".join(lines) + "\n")


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap(request: Request):
    base = str(request.base_url).rstrip("/")
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
           f"<url><loc>{base}/</loc><changefreq>monthly</changefreq></url></urlset>\n")
    return Response(xml, media_type="application/xml")


app.mount("/", StaticFiles(directory=ROOT / "static", html=False), name="static")
