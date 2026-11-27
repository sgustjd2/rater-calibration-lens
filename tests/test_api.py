from fastapi.testclient import TestClient

from app.demo import generate
from app.main import app

client = TestClient(app)


def test_demo():
    r = client.get("/api/demo")
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "demo"
    assert [m["status"] for m in body["models"]] == ["ok", "ok", "ok"]
    assert body["profile"]["n"] == 500


def test_upload_csv_cp949_roundtrip():
    df, _ = generate(n=200, seed=9)
    data = df.to_csv(index=False).encode("cp949")
    r = client.post("/api/analyze", files={"file": ("평가.csv", data, "text/csv")})
    assert r.status_code == 200, r.text
    assert r.json()["profile"]["n"] == 200


def test_upload_validation_error():
    df, _ = generate(n=200, seed=9)
    data = df.drop(columns=["rater_id"]).to_csv(index=False).encode()
    r = client.post("/api/analyze", files={"file": ("x.csv", data, "text/csv")})
    assert r.status_code == 422
    assert any("rater_id" in e for e in r.json()["errors"])


def test_upload_rejects_other_types():
    r = client.post("/api/analyze", files={"file": ("x.txt", b"a", "text/plain")})
    assert r.status_code == 415


def test_evidence_and_template_and_index():
    assert len(client.get("/api/evidence").json()["rows"]) > 0
    t = client.get("/api/template.csv")
    assert t.status_code == 200 and "employee_id" in t.text
    assert client.get("/").status_code == 200
    d = client.get("/api/demo.csv")
    assert d.status_code == 200 and d.text.count("\n") == 501  # 헤더 + 500명


def _rows_from(body):
    """화면이 보내는 것과 같은 행: 응답의 employees에서 입력 열만 다시 만든다."""
    keep = ["employee_id", "employee_name", "rater_id", "rater_name", "department", "job_level", "tenure_years", "goal_difficulty", "rating_score"]
    return [{k: e[k] for k in keep if k in e} for e in body["employees"]]


def test_employees_carry_input_columns_for_reanalysis():
    e = client.get("/api/demo").json()["employees"][0]
    for col in ["tenure_years", "goal_difficulty", "rater_name"]:
        assert col in e


def test_reanalyze_rows_reflects_edited_score():
    body = client.get("/api/demo").json()
    rows = _rows_from(body)
    top = min(body["employees"], key=lambda e: e["raw_rank"])  # 원점수 최하위
    for r in rows:
        if r["employee_id"] == top["employee_id"]:
            r["rating_score"] = 5.0
    r = client.post("/api/analyze/rows", json={"rows": rows})
    assert r.status_code == 200, r.text
    new = {e["employee_id"]: e for e in r.json()["employees"]}[top["employee_id"]]
    assert new["rating_score"] == 5.0
    assert new["raw_rank"] > 400  # 최하위 → 상위권으로
    assert new["rank_baseline"] > 400  # 보정 순위도 다시 계산됨


def test_reanalyze_rows_validation_error():
    rows = _rows_from(client.get("/api/demo").json())
    rows[0]["rating_score"] = "abc"
    r = client.post("/api/analyze/rows", json={"rows": rows})
    assert r.status_code == 422


def test_reanalyze_rows_rejects_infinite_score():
    rows = _rows_from(client.get("/api/demo").json())
    rows[0]["rating_score"] = float("inf")
    r = client.post("/api/analyze/rows", content=__import__("json").dumps({"rows": rows}), headers={"Content-Type": "application/json"})
    assert r.status_code == 422


def test_landing_is_indexable_with_seo_meta():
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    html = r.text
    for needle in ['<html lang="ko"', '<meta name="description"', 'property="og:title"', 'application/ld+json', '"SoftwareApplication"', '"FAQPage"', "<h1"]:
        assert needle in html, needle
    assert html.count("<h1") == 1
    assert "noindex" not in html


def test_app_moved_to_app_path_and_not_indexed():
    r = client.get("/app")
    assert r.status_code == 200
    assert 'id="app"' in r.text and 'name="robots" content="noindex' in r.text


def test_robots_and_sitemap():
    robots = client.get("/robots.txt")
    assert robots.status_code == 200
    # /app은 막지 않는다: 막으면 크롤러가 noindex를 못 읽어 URL만 색인될 수 있음
    assert "Disallow: /api" in robots.text and "Disallow: /app" not in robots.text and "Sitemap:" in robots.text
    sm = client.get("/sitemap.xml")
    assert sm.status_code == 200 and "<loc>" in sm.text and "/app" not in sm.text


def test_app_sends_noindex_header_and_duplicates_redirect():
    assert "noindex" in client.get("/app").headers.get("x-robots-tag", "")
    for path, target in [("/landing.html", "/"), ("/index.html", "/app")]:
        r = client.get(path, follow_redirects=False)
        assert r.status_code in (301, 308) and r.headers["location"] == target


def test_webp_served_with_image_type():
    assert client.get("/assets/hero.webp").headers["content-type"] == "image/webp"
