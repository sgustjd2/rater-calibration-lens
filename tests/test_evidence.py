"""분석 근거: 부분 비무작위 배정 수정 뒤의 결과가 앱에 반영됐는지."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "data" / "evidence.json").read_text(encoding="utf-8"))["rows"]


def pick(assignment, sd):
    return next(r for r in ROWS if r["n"] == 500 and r["rater_sd_true"] == sd and r["assignment"] == assignment
                and r["model"] == "baseline" and r["cutoff_pct"] == 20)


def test_assignment_changes_direction():
    # 배정이 성과와 얽히면 평가자 SD 0.15에서 보정이 선정오류를 키운다 (무작위 배정에서는 줄인다)
    assert pick("random", 0.15)["classification"] == "개선"
    assert pick("partial_nonrandom", 0.15)["classification"] == "악화"
    assert pick("partial_nonrandom", 0.35)["classification"] == "개선"


def test_intro_page_states_both_conditions():
    html = (ROOT / "app" / "static" / "landing.html").read_text(encoding="utf-8")
    assert "−2.04" not in html and "+3.91" in html and "−1.90" in html
