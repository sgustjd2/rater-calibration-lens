"""Stop: tests/가 있으면 pytest 실행. 실패 시 exit 2로 종료를 막고 실패 내용을 Claude에게 전달."""
import json
import os
import subprocess
import sys
sys.stderr.reconfigure(encoding="utf-8")
from pathlib import Path

data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig") or "{}")
if data.get("stop_hook_active"):  # 이미 한 번 막았으면 무한 루프 방지
    sys.exit(0)

root = Path(os.environ.get("CLAUDE_PROJECT_DIR", "."))
if not (root / "tests").is_dir():
    sys.exit(0)

r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "--no-header"], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")
if r.returncode not in (0, 5):  # 5 = 테스트 없음
    print("pytest 실패 — 고친 뒤 종료하세요:\n" + (r.stdout + r.stderr)[-3000:], file=sys.stderr)
    sys.exit(2)
