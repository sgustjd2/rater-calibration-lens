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
