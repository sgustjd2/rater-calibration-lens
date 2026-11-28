# TASKS

## 하네스
- [x] prd.md
- [x] CLAUDE.md, .claude/settings.json (권한·hooks), agents 2, skill verify, launch.json
- [x] hooks 동작 확인 (post_edit 문법·가드레일, stop pytest)
- [x] git init + .gitignore

## 개발
- [x] app/analysis.py — 검증, MixedLM 3모형, 순위 지표 (+ tests/test_analysis.py)
- [x] app/demo.py — 가상 데모 데이터 (기말 생성식)
- [x] data/evidence.json — 기말 simulation_summary final 단계 요약
- [x] app/main.py — /api/demo, /api/analyze, /api/evidence, /api/template.csv, /api/demo.csv (+ tests/test_api.py)
- [x] app/static — KPI, 평가자 효과, 명단 비교, 검토·사유, CSV, 검증 근거 (stageshow craft 원칙 적용)
- [x] 중간계획서 피드백 반영: 조직 맥락(가상 조직 시나리오, 면담 가능 인원 입력), 가상데이터셋 다운로드
- [x] stats-reviewer 검토: 차단 없음 (기말 결과표 재현 일치: 교체율 23%, 겹침 77)
- [x] ui-reviewer 1차 차단 3건 반영 (입력 테두리 대비, 포커스 유실, 근거 탭 상태)
- [x] 디자인 2차: ERP 셸(GNB·LNB·조회조건·목록-상세·상태바) + HR SaaS 레퍼런스(사람 우선 셀, 보정 보드, 상세 패널)
- [x] 문구: korean-copy 스킬(im-not-ai 원리 요약)로 문단 → 라벨·표
- [x] 선택 열 employee_name / rater_name (+ 테스트), 데모에 가상 이름
- [x] ui-reviewer 2차 차단 8건 반영 (대비, 화면 전환·필터·일괄 포커스, 상태바 live 제거, 보드 SVG role, 근거 재시도, 인쇄 고지)
- [x] 반응형: 태블릿(≤1180) 상세 오른쪽 서랍, 모바일(≤768) 메뉴 서랍·표→카드·상세 전체화면 시트·상세 필터 접기·보드 작은 viewBox
- [x] 디자인 3차: AI 템플릿 느낌 제거 → ERP 그리드 문서형 (어두운 GNB, 반경 4px, 회색 띠 패널 머리, 표 열 구분선, KPI 한 줄 띠, 중립 아바타, 주황 제거·제외는 빈 원)
- [x] 시각화 개선: 보정 보드 칸 음영·눈금선·대각선(순위 변화 없음)·경계 라벨·인원 크게, 성향 막대 굵게+눈금
- [x] ui-reviewer 3차 차단 3건 반영 (세그먼트 포커스 링 잘림, 제외 점 포커스, 비활성 메뉴 대비)
- [x] 메뉴: 데이터 없이 누르면 데모를 불러와 그 화면으로 이동 (전에는 불러오기로 되돌아가 메뉴가 안 열리는 것처럼 보임)
- [x] 디자인 4차: 엑셀 느낌 제거 → 차가운 중립·흰 카드(반경 10)·표 열 구분선 제거, 기본 글자 13→15px, 보드 칸 색(파랑/호박)·이동선, KPI 색 띠
- [x] ui-reviewer 4차 차단 1건 반영 (제외 점 대비 1.93:1 → 테두리 #a35200), 모바일 상세 top 52px, 데모 중복 요청 방지, 고지 "자동 적용 아님"
- [x] 기말보고서 판단 규칙 반영: 모형 일치 표시(3개 모형 일치 / 모형 2/3 · 근거 확인), 최종 명단 정원 k 경고, 검토 기록 CSV 모형일치 열
- [x] 사업성_검토.md: 보고서 규칙↔기능 대응, 사업성 판정, 시장 추정, 판매 형태, 발표 메시지
- [x] /verify 통과 (2026-11-20: pytest, 가드레일, /api/demo 3모형 ok, 데모→30%→결정·사유→CSV, 1280·1024)
- [x] 평가 점수 입력·수정 → 자동 재보정: POST /api/analyze/rows (메모리 처리) + "평가 점수 입력" 화면, 수정 표시·되돌리기, 검토 기록 CSV 점수수정전 열 (+ 테스트 3)

- [x] HR 진단 확장: 적용 판단 카드, 평가자 성향 95% 범위·기준 확인 권고 (+테스트 2), 조직 영향, 데이터 진단, 면담 운영 계획
- [x] stats-reviewer · ui-reviewer 5차 검토 반영 (차단 5건: 적용 판단을 기본 통제모형·500명 고정, 1점 미만 점수 진단 화면 오류, 최종 명단 열 순서, 히스토그램 대비, 모바일 주차/담당 배치)
- [x] 경쟁 조사(Lattice·Culture Amp·Leapsome·Workday·Workleap·플렉스·레몬베이스) → 평가자 점수 분포 히트맵, 검토 이력, 보드 칸 클릭 필터, 명단 확정·잠금
- [x] ui-reviewer 6차 검토 반영 (차단 1건: 768px 이하 히트맵·이력 표 잘림 → 가로 스크롤)
- [x] stageshow craft 점검: 한 숫자만 크게(KPI 32→26px, 보드 인원이 주인공), 보정 보드를 첫 화면에(위 영역 압축·보드 높이 380), 이름 아바타 사람별 색(대비 6.2:1+), 1440 검토 표 잘림 해소(모형 일치 짧은 표기)
- [x] 현업 사용성 검토(현업_사용성_검토.md): 한글 열 이름 인식, 데이터 경고 사라지는 버그 수정, 등급형 점수 경고, 작업 저장·이어하기, 판정 문구 실무 언어 (+테스트 2)
- [x] stats-reviewer · ui-reviewer 7차 검토 반영 (작업 저장 버튼 스타일 우선순위, 같은 항목 후보 열 경고)
- [x] 전역 스킬 design-refs (레퍼런스 사이트별 용도, 효과 번역 규칙, 한국형 템플릿, SEO·버튼·반응형 체크리스트)
- [x] 공개 소개 페이지 `/` (한국형 B2B SaaS 템플릿, 실제 앱 화면 캡처, FAQ·SoftwareApplication JSON-LD, OG, robots·sitemap), 앱은 `/app`(noindex) (+테스트 3)
- [x] 앱 버튼 눌림 피드백, 모바일 터치 44px
- [x] ui-reviewer 8차 검토 반영 (모바일 고정 버튼이 키보드 포커스를 가리는 문제, robots가 /app noindex를 막는 문제, 중복 주소 리디렉트, webp MIME, dl 구조, 탭 패널 tabindex)
- [x] 소개 페이지와 앱 헤더 통일(흰 GNB·같은 로고 마크·높이 64/56px), AI 대시보드식 색 띠 KPI 카드 → 구분선 한 줄 띠(요약·근거·진단·조직 영향 공통), 소개 페이지 캡처 갱신
- [x] 국내 B2B SaaS 톤 정리: 연회색 바탕 #f2f4f6 + 테두리 없는 흰 카드(반경 10/12/16), 회색 채움 보조 버튼, 머리 띠 없는 표, 소개 페이지 같은 톤·캡처 갱신 (ui-reviewer 차단 없음)
- [x] GitHub Pages 배포 준비: 요청 처리를 app/pybridge.py로 모아 서버·브라우저(Pyodide 314.0.8) 공용, scripts/build_pages.py 정적 빌드(상대 경로), .github/workflows/pages.yml (+테스트 5). 로컬 정적 서버에서 서버와 결과 일치 확인(모형 수치 6자리·전원 순위 해시 동일)
- [x] GitHub 저장소 생성·푸시·Pages 활성화 (sgustjd2/rater-calibration-lens, https://sgustjd2.github.io/rater-calibration-lens/ 실배포에서 데모 분석 확인)
- [x] 애니메이션(CSS, 200ms 이하·reduced-motion 시 끔): 메뉴 현재 표시 막대·아이콘, 버튼 눌림·아이콘 이동, 화면 전환 순차 등장, 결정 버튼 톡, 막대·보드 점(화면 진입 때만), 소개 페이지 메뉴 밑줄·탭·FAQ·스크롤 등장. 상세 패널 위 16px 어긋남 수정. ui-reviewer 차단 없음, 참고 4건 반영
- [x] 소개 페이지 연출 모션: 히어로 보정 보드 모션 그래픽(데모 500명 실제 결과 SVG, 10초 반복, 멈춤 버튼·화면 밖 정지), 문구·섹션 순차 등장, 버튼·카드·탭·메뉴·FAQ·이미지 호버 애니메이션. ui-reviewer 차단 2건 반영(JS 없을 때 모션 정지, 떠 있는 버튼 위쪽 클릭 유실)
- [x] 소개 페이지 18초 모션 스토리(story.js, WAAPI 4장면: 점수의 줄→평가자의 선→맞춘 선→확정, 재생·정지·장면 이동), 상단 메뉴 현재 위치·읽기 진행 막대. 참고: gpters post-64573의 장면형 모션그래픽. ui-reviewer 차단 2건 반영(정지 중 장면 버튼, 좁은 화면 파란 글자 대비)
- [x] 소개 페이지를 toss.im 같은 흐름으로 재구성(배치 방식만 참고, 로고·문구·이미지 미사용): 화면을 채우는 히어로 카드+큰 문구, 스크롤 고정 기능 구간, 가로 카드, 어두운 전면 스토리, 큰 숫자, 마무리+링크 목록. ui-reviewer 차단 5건 반영(좁은 화면 잘림, 기능 이미지 대체 텍스트, 글·화면 동기화, 인쇄, 23명 출처)
- [x] 앱 화면 전체가 화면보다 아래로 더 스크롤되던 문제(요약·평가자 성향·최종 명단·데이터 진단, 좁은 폭의 분석 근거): 스크롤 영역(.content, .table-wrap)에 position이 없어 안의 .sr-only가 문서 높이를 늘림 → position: relative, 회귀 테스트 tests/test_layout.py
## 다음 (PoC 이후)
- [ ] 사업성_검토.md 7절: 경쟁 제품 데모 확인, KOSIS 기업 수, EU AI Act 조문 확인
- [ ] 비즈니스 모델 검증: HR 실무자 인터뷰 10명 (prd.md 8절 가설 표)
- [ ] 발표용 데모 영상/히어로 이미지 (stageshow React 키트, 필요 시)

## 발견
- 모션 200ms 제한의 예외: 소개 페이지는 사용자 요청(2026-11-28)으로 연출 모션 허용. 업무 앱은 200ms 이하 유지.
- 히어로 모션(애니메이션 168개)은 느린 모바일에서 부담 (headless, CPU 4배 감속 시 메인 스레드 88%, 화면 밖·멈춤 시 약 10%). 실기기 확인 필요.
- Pyodide 314.0.8은 statsmodels 0.14.6·pandas 3.0.2 (서버 0.15.0·2.3.3)지만 데모 결과는 순위·수치까지 동일. openpyxl은 기본 묶음에 없어 xlsx 첫 업로드 때 micropip 설치.
- GitHub Pages·Netlify는 정적 호스팅이라 FastAPI를 못 돌림 → 브라우저 실행으로 해결, 직원 데이터가 브라우저 밖으로 안 나감.
- 앱 셸이 100vh 고정 + 내부 스크롤이라 헤드리스 캡처 시 화면 밖 카드가 잘림 → 캡처 때만 높이 고정 해제 스타일 주입.
- og:image는 배포 도메인이 없어 상대 경로. 배포 시 절대 URL로 바꿔야 SNS 미리보기가 확실히 뜸.
- 레퍼런스 사이트(Godly·Refero)는 Chrome에서 탐색이 끝나지 않아 실화면 확인 못 함.
- 데이터 경고가 hashchange 뒤 route()의 setStatus("")에 지워져 사용자가 볼 수 없었다 (기존 버그) → S.pendingNotes로 전환 뒤 표시.
- 적용 판단은 계획서 "평가자 분산에 가장 가까운"을 기말 코드와 같이 SD 기준 최근접으로 구현 (SD 0.075/0.25 경계 vs 분산 기준 0.106/0.269). SD 0.08~0.106 구간에서만 결론이 달라질 수 있음.
- 평가자 오차 범위는 statsmodels 조건부 분산 기반이라 고정효과·분산성분 불확실성을 빼서 약간 좁다 → 화면에 "근사"로 표기.
- 백그라운드 서버(launch.json)는 --reload가 없어 백엔드 수정 후 재시작해야 새 API가 잡힌다 (405 원인).
- designrefs.com은 레퍼런스 사이트 링크 모음(HR 항목 없음). Nicelydone 검색은 로그인 필요. 같은 업종 공개 제품 화면(Lattice 성과관리)에서 구조만 참고.
- 정적 파일이 브라우저 캐시에서 예전 버전으로 뜸 → Cache-Control: no-cache 미들웨어.
- `[hidden]`이 `display:flex`에 지는 문제 → 전역 `[hidden]{display:none!important}`.
- im-not-ai는 설치하지 않고 원리만 `.claude/skills/korean-copy`로 정리 (외부 코드 미설치).
- 세션 중 만든 `.claude/agents/*`는 다음 세션부터 subagent_type으로 등록된다. 이번엔 general-purpose에 정의 파일을 읽혀 실행.
- PowerShell 파이프는 stdin에 BOM을 붙인다 → hooks는 utf-8-sig로 읽음.
- 방향 색: 관대/엄격, 들어옴/빠짐은 판단이 아니므로 녹/적 대신 파랑/호박 2색 (사용자 요청으로 회색 → 호박).
- 면담 인원 k는 화면에서 임의 입력 → 교체율은 프론트에서 순위로 계산. 백엔드 cutoffs(10/20/30)는 테스트·참조용.
