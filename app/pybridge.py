"""요청 처리 핵심. FastAPI(app/main.py)와 브라우저 Pyodide(app/static/pyapi.js)가 같은 함수를 쓴다.

각 함수는 (HTTP 상태, 본문 dict)를 돌려준다. 브라우저용 *_json 함수는 같은 결과를 JSON 문자열로 감싼다.
업로드 데이터는 메모리에서만 다루고 디스크에 쓰지 않는다 (prd.md 4절).
"""
from __future__ import annotations

import io
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from app import analysis
from app.demo import generate

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 20000


def _run(df: pd.DataFrame, source: str) -> tuple[int, dict]:
    try:
        return 200, {"source": source, **analysis.analyze(df)}
    except analysis.ValidationError as e:
        return 422, {"errors": e.errors}


def read_table(name: str, data: bytes) -> tuple[int, pd.DataFrame | dict]:
    suffix = Path(name).suffix.lower()
    if suffix == ".xlsx":
        return 200, pd.read_excel(io.BytesIO(data), engine="openpyxl")
    if suffix == ".csv":
        for enc in ("utf-8-sig", "cp949"):  # 한국어 엑셀 CSV는 cp949가 흔함
            try:
                return 200, pd.read_csv(io.BytesIO(data), encoding=enc)
            except UnicodeDecodeError:
                continue
        return 422, {"detail": "CSV 인코딩을 읽을 수 없습니다. UTF-8 또는 CP949로 저장해 주세요."}
    return 415, {"detail": "CSV 또는 xlsx 파일만 올릴 수 있습니다."}


def demo() -> tuple[int, dict]:
    return _run(generate()[0], "demo")


def analyze_file(name: str, data: bytes) -> tuple[int, dict]:
    if len(data) > MAX_BYTES:
        return 413, {"detail": "파일은 5MB 이하만 올릴 수 있습니다."}
    try:
        status, df = read_table(name or "", data)
    except Exception as e:  # noqa: BLE001 — 깨진 파일은 사용자에게 문장으로 알린다
        return 422, {"errors": [f"파일을 읽지 못했습니다: {type(e).__name__}"]}
    if status != 200:
        return status, df
    return _run(df, "upload")


def analyze_rows(rows: list[dict]) -> tuple[int, dict]:
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        return 422, {"detail": f"rows는 {MAX_ROWS}행 이하 목록이어야 합니다."}
    return _run(pd.DataFrame(rows), "edited")


# ── 브라우저(Pyodide)용: JSON 문자열로 주고받는다 ──
def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, np.generic):
        o = o.item()
    if isinstance(o, float) and not math.isfinite(o):
        return None
    return o


def _wrap(result: tuple[int, dict]) -> str:
    status, body = result
    return json.dumps({"status": status, "body": _clean(body)}, ensure_ascii=False)


def demo_json() -> str:
    return _wrap(demo())


def analyze_rows_json(body: str) -> str:
    try:
        rows = json.loads(body).get("rows")
    except (ValueError, AttributeError):
        return _wrap((422, {"detail": "요청 형식이 올바르지 않습니다."}))
    return _wrap(analyze_rows(rows))


def analyze_file_json(name: str, data) -> str:
    if hasattr(data, "to_bytes"):  # Pyodide JsProxy(Uint8Array)
        data = data.to_bytes()
    return _wrap(analyze_file(name, bytes(data)))
