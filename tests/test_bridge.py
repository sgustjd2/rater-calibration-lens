"""브라우저 배포판(Pyodide)이 쓰는 JSON 경로가 서버 API와 같은 결과를 내는지."""
import json

from fastapi.testclient import TestClient

from app import pybridge
from app.demo import generate
from app.main import app

client = TestClient(app)


def test_demo_json_matches_api():
    out = json.loads(pybridge.demo_json())
    assert out["status"] == 200
    assert out["body"] == client.get("/api/demo").json()


def test_rows_json_roundtrip_and_errors():
    body = client.get("/api/demo").json()
    rows = [{k: e[k] for k in ("employee_id", "rater_id", "department", "job_level", "tenure_years", "rating_score")} for e in body["employees"]]
    ok = json.loads(pybridge.analyze_rows_json(json.dumps({"rows": rows})))
    assert ok["status"] == 200 and ok["body"]["profile"]["n"] == 500
    bad = json.loads(pybridge.analyze_rows_json("not json"))
    assert bad["status"] == 422


def test_file_json_csv_and_type_errors():
    df, _ = generate(n=200, seed=9)
    ok = json.loads(pybridge.analyze_file_json("x.csv", df.to_csv(index=False).encode("cp949")))
    assert ok["status"] == 200 and ok["body"]["source"] == "upload"
    assert json.loads(pybridge.analyze_file_json("x.txt", b"a"))["status"] == 415
    assert json.loads(pybridge.analyze_file_json("x.csv", b"x" * (pybridge.MAX_BYTES + 1)))["status"] == 413


def test_json_has_no_nan_tokens():
    assert "NaN" not in pybridge.demo_json() and "Infinity" not in pybridge.demo_json()
