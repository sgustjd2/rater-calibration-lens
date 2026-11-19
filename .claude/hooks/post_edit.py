"""PostToolUse(Edit|Write): .py 문법 검사 + performance_true 가드레일. exit 2 = Claude에게 차단 사유 전달."""
import json
import py_compile
import sys
sys.stderr.reconfigure(encoding="utf-8")
from pathlib import Path

GUARDED = {"analysis.py", "main.py"}  # app/ 아래 실제 데이터 경로

data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig") or "{}")
path = Path((data.get("tool_input") or {}).get("file_path", ""))
if path.suffix != ".py" or not path.exists():
    sys.exit(0)

try:
    py_compile.compile(str(path), doraise=True)
except py_compile.PyCompileError as e:
    print(f"문법 오류: {e.msg}", file=sys.stderr)
    sys.exit(2)

if path.parent.name == "app" and path.name in GUARDED and "performance_true" in path.read_text(encoding="utf-8"):
    print(f"가드레일 위반: {path.name}에 performance_true 사용 금지 (prd.md 4절)", file=sys.stderr)
    sys.exit(2)
