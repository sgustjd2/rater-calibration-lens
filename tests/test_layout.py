"""앱 화면 레이아웃: 스크롤 영역이 안의 숨김 글자를 가둬 문서 전체가 늘어나지 않는지."""
import re
from pathlib import Path

CSS = (Path(__file__).resolve().parents[1] / "app" / "static" / "app.css").read_text(encoding="utf-8")


def test_scroll_areas_contain_absolute_children():
    # 스크롤 영역에 position이 없으면 안의 .sr-only(absolute)가 문서 높이를 늘려 화면 전체가 스크롤된다
    for selector in (".content", ".table-wrap"):
        rule = re.search(rf"^{re.escape(selector)} \{{([^}}]*)\}}", CSS, re.M)
        assert rule and "position: relative" in rule.group(1), selector
