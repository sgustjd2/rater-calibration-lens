// Rater Calibration Lens — 화면 로직
// 상태는 브라우저 메모리에만 둔다. 업로드 값은 textContent로만 그린다 (XSS 방지).
const $ = (id) => document.getElementById(id);
const NS = "http://www.w3.org/2000/svg";
const S = {
  data: null, source: "", model: "baseline", k: 0, view: "load",
  decisions: new Map(), // 사번 → { include: true|false|null, reason }
  f: { kind: "", dept: "", rater: "", state: "", q: "" },
  sel: null, checked: new Set(), evidence: null, evN: 500, assign: "unknown", dirty: false,
  edits: new Map(), sq: "", // 점수 수정: 사번 → 처음 점수
  log: [], snap: {}, signed: null, // 검토 이력 · 사유 입력 전 값 · 명단 확정 시각
  impactDim: "department", ops: { hrbp: 2, weeks: 4 }, // 운영 기본값: prd 2-1 가상 조직 (HRBP 2명 · 4주)
};
// GitHub Pages 배포판(data-mode="static")은 서버 대신 브라우저 Python(pyapi.js)으로 같은 분석을 돌린다
const STATIC = document.documentElement.dataset.mode === "static";
const api = (path, init) => (STATIC ? window.RCLPy.call(path, init) : fetch(path, init));
const SHEET = matchMedia("(max-width: 1180px)"); // 상세를 시트로 띄우는 폭
const MOBILE = matchMedia("(max-width: 768px)");
const MODEL_LABEL = { unadjusted: "평가자 성향만", baseline: "부서·직급·근속 반영 (권장)", goal_difficulty: "목표 난이도까지 반영" };
const VIEWS = {
  load: { title: "데이터 불러오기" },
  summary: { title: "보정 결과 요약", needs: true, cond: true },
  review: { title: "면담 대상 검토", needs: true, cond: true, condReview: true },
  raters: { title: "평가자 성향", needs: true, cond: true },
  scores: { title: "평가 점수 입력", needs: true },
  final: { title: "최종 면담 명단", needs: true, cond: true },
  impact: { title: "조직 영향", needs: true, cond: true },
  quality: { title: "데이터 진단", needs: true, cond: true },
  evidence: { title: "분석 근거" },
};
const f2 = (x) => (x == null ? "–" : Number(x).toFixed(2));
const f3 = (x) => (x == null ? "–" : Number(x).toFixed(3));
const signed = (x, d = 2) => (x > 0 ? "+" : x < 0 ? "−" : "±") + Math.abs(x).toFixed(d);
const lean = (x) => (Math.abs(x) < 0.05 ? "보통" : x > 0 ? "관대" : "엄격");
const leanCls = (x) => (Math.abs(x) < 0.05 ? "lean-mid" : x > 0 ? "lean-up" : "lean-down");

/* ---------- DOM 도우미 ---------- */
function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat()) if (c != null && c !== false) el.append(c instanceof Node ? c : String(c));
  return el;
}
function s(tag, attrs = {}, ...kids) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v != null) el.setAttribute(k, v);
  }
  for (const c of kids.flat()) if (c != null) el.append(c instanceof Node ? c : String(c));
  return el;
}
const fill = (el, ...kids) => el.replaceChildren(...kids.flat().filter((c) => c != null && c !== false));
const icon = (name) => { const v = s("svg", { class: "i", "aria-hidden": "true" }); v.append(s("use", { href: `#i-${name}` })); return v; };

// 다시 그려도 키보드 포커스를 잃지 않게 data-fid로 복원 (WCAG 2.4.3)
function keepFocus(fn, fallback) {
  const fid = document.activeElement?.dataset?.fid;
  fn();
  if (!fid) return;
  const el = document.querySelector(`[data-fid="${CSS.escape(fid)}"]`) || fallback?.();
  el?.focus();
}
// 방금 누른 요소에만 짧은 확인 동작 (동작 줄이기 설정이면 생략)
function pop(fid) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  document.querySelector(`[data-fid="${CSS.escape(fid)}"]`)?.animate([{ transform: "scale(.9)" }, { transform: "scale(1.08)" }, { transform: "scale(1)" }], { duration: 180, easing: "ease-out" });
}
const reviewFallback = () => document.querySelector("#detail .decide button") || $("ck-all");
function setStatus(msg, kind = "", list = []) {
  const el = $("status");
  el.className = "status " + kind;
  el.replaceChildren(msg || "", ...(list.length ? [h("ul", {}, list.map((e) => h("li", {}, e)))] : []));
}
let toastTimer;
function toast(msg) {
  const t = $("toast");
  t.textContent = msg; t.classList.add("on");
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove("on"), 2600);
}

/* ---------- 사람 표시 ---------- */
const tone = (id) => [...String(id)].reduce((a, c) => a + c.charCodeAt(0), 0) % 6;
const initials = (name) => (/[가-힣]/.test(name) ? name.slice(-2) : name.slice(0, 2).toUpperCase());
const empName = (e) => e.employee_name || e.employee_id;
const raterOf = (id) => model().raters.find((r) => r.rater_id === id);
const raterName = (id) => raterOf(id)?.rater_name || id;
// 한글로 끝나면 받침에 따라 은/는, 아니면(사번 등) 은(는)
const topicJosa = (w) => {
  const c = String(w).trim().slice(-1).charCodeAt(0) - 0xac00;
  return c >= 0 && c < 11172 ? (c % 28 ? "은" : "는") : "은(는)";
};
const avatar = (id, name, size = "") => h("span", { class: `av ${size}`, "data-tone": tone(id), "aria-hidden": "true" }, initials(name));
function person(e, opts = {}) {
  const nameEl = opts.button
    ? h("button", { type: "button", class: "name-btn", "data-fid": `row:${e.employee_id}`, onclick: opts.button }, empName(e))
    : h("span", { class: "person-name" }, empName(e));
  return h("div", { class: "person" }, avatar(e.employee_id, empName(e)),
    h("div", {}, nameEl, h("div", { class: "person-sub" }, `${e.employee_id} · ${e.department} · ${e.job_level}`)));
}
function raterCell(id, withAvatar = true) {
  const r = raterOf(id);
  return h("div", { class: "person" }, withAvatar ? avatar(id, raterName(id), "sm") : null,
    h("div", {}, h("span", {}, raterName(id)), " ", h("span", { class: `person-sub ${leanCls(r.effect)}` }, `${lean(r.effect)} ${signed(r.effect)}`)));
}

/* ---------- 데이터 ---------- */
async function load(promise, label, target = "summary", keep = false) {
  setStatus(keep ? "수정한 점수로 다시 보정하는 중 · 보정 모형 3개 적합" : `${label} 분석 중 · 보정 모형 3개 적합`);
  try {
    const r = await promise;
    const body = await r.json().catch(() => ({}));
    if (!r.ok) {
      setStatus(keep ? "다시 보정 실패 · 점수를 다시 고치거나 수정을 되돌리세요" : "불러오기 실패 · 아래 항목을 고친 뒤 다시 올려 주세요", "error", body.errors || [body.detail || `HTTP ${r.status}`]);
      if (keep) keepFocus(render); // 고친 점수는 화면에 남겨 되돌릴 수 있게
      return;
    }
    S.data = body;
    if (keep) { // 점수 수정 후 재보정: 검토 결정·조건은 그대로 둔다
      fillConditions();
      setStatus(body.warnings.length ? "데이터 확인 필요" : "", body.warnings.length ? "warn" : "", body.warnings);
      keepFocus(render);
      toast(`점수 수정 ${S.edits.size}건 반영 · 다시 보정했습니다`);
      return true;
    }
    S.source = label; S.edits.clear(); S.sq = "";
    S.decisions.clear(); S.checked.clear(); S.sel = null; S.dirty = false; S.log = []; S.snap = {}; S.signed = null;
    S.k = Math.max(1, Math.round(body.profile.n * 0.2));
    S.f = { kind: "", dept: "", rater: "", state: "", q: "" };
    if (!body.models.some((m) => m.model === S.model && m.status !== "failed")) S.model = body.models.find((m) => m.status !== "failed")?.model;
    const failed = body.models.filter((m) => m.status === "failed").map((m) => `${MODEL_LABEL[m.model]} 모형 수렴 실패 · 제외`);
    const notes = [...body.warnings, ...failed];
    fillConditions();
    toast(`${body.profile.n.toLocaleString()}명 분석 완료`);
    S.pendingNotes = notes.length ? notes : null; // route()가 상태를 지우므로 화면 전환 뒤에 보여준다
    go(target);
    return true;
  } catch {
    setStatus("서버 연결 실패 · 앱 실행 상태를 확인해 주세요", "error");
    if (keep) keepFocus(render);
  }
}

// 점수를 고치면 같은 입력 열로 다시 분석한다 (서버 메모리에서만 처리)
const INPUT_COLS = ["employee_id", "employee_name", "rater_id", "rater_name", "department", "job_level", "tenure_years", "goal_difficulty", "prior_score", "rating_score"];
let reTimer;
function reanalyze() {
  clearTimeout(reTimer);
  reTimer = setTimeout(async () => {
    if (S.loading) { reanalyze(); return; } // ponytail: 진행 중이면 끝난 뒤 한 번 더
    S.loading = true;
    const rows = S.data.employees.map((e) => Object.fromEntries(INPUT_COLS.filter((c) => c in e).map((c) => [c, e[c]])));
    try {
      await load(api("/api/analyze/rows", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ rows }) }), S.source, S.view, true);
    } finally { S.loading = false; }
  }, 300);
}
function setScore(e, raw) {
  if (locked()) { keepFocus(render); return; }
  const v = Math.round(Number(raw) * 100) / 100;
  if (raw === "" || !(v >= 1 && v <= 5)) { setStatus("평가 점수는 1.00~5.00 사이 숫자로 입력하세요", "error"); keepFocus(render); return; }
  const id = e.employee_id;
  if (v === e.rating_score) return;
  if (!S.edits.has(id)) S.edits.set(id, e.rating_score);
  if (S.edits.get(id) === v) S.edits.delete(id);
  logEvent("평가 점수", id, f2(e.rating_score), f2(v));
  e.rating_score = v; S.dirty = true;
  reanalyze();
}
function resetScores() {
  if (locked()) return;
  for (const e of S.data.employees) if (S.edits.has(e.employee_id)) e.rating_score = S.edits.get(e.employee_id);
  S.edits.clear(); reanalyze();
}

const model = () => S.data.models.find((m) => m.model === S.model);
const dec = (id) => S.decisions.get(id) || { include: null, reason: "" };
// 모형 일치 (기말 보고서 판단 규칙): 산출된 보정 모형 중 이 사람의 포함·제외 방향이 같은 수.
// 모두 같으면 우선 검토, 다르면 평가 근거·목표 난이도 확인.
function agreement(e, t) {
  const ok = S.data.models.filter((m) => m.status !== "failed");
  return { same: ok.filter((m) => (e[`rank_${m.model}`] <= S.k) === (t !== "out")).length, total: ok.length };
}
const agreeText = ({ same, total }) => (same === total ? `${total}개 모형 일치` : `모형 ${same}/${total} · 근거 확인`);
const agreeShort = ({ same, total }) => (same === total ? `모형 ${total}/${total} 일치` : `모형 ${same}/${total} 확인`); // 표 칸용

function lists() {
  const m = model(), k = S.k, key = `rank_${m.model}`;
  const emp = S.data.employees;
  const inRaw = (e) => e.raw_rank <= k, inAdj = (e) => e[key] <= k;
  const entered = emp.filter((e) => inAdj(e) && !inRaw(e)).sort((a, b) => a[key] - b[key]);
  const left = emp.filter((e) => inRaw(e) && !inAdj(e)).sort((a, b) => a.raw_rank - b.raw_rank);
  const both = emp.filter((e) => inRaw(e) && inAdj(e)).sort((a, b) => a[key] - b[key]);
  const changed = [...entered.map((e) => ({ t: "in", e })), ...left.map((e) => ({ t: "out", e }))];
  const decided = changed.filter(({ e }) => dec(e.employee_id).include != null);
  const noReason = decided.filter(({ e }) => !dec(e.employee_id).reason.trim());
  const finalRows = [
    ...both.map((e) => ({ e, why: "공통" })),
    ...changed.filter(({ e }) => dec(e.employee_id).include === true).map(({ t, e }) => ({ e, why: t === "in" ? "보정 반영" : "원점수 유지" })),
  ].sort((a, b) => a.e[key] - b.e[key]);
  return { k, key, entered, left, both, changed, decided, noReason, finalRows, open: changed.length - decided.length };
}
// 검토 이력 (Culture Amp 활동 기록 · Leapsome 조정 전 값 표시 참고)
const choice = (v) => (v === true ? "포함" : v === false ? "제외" : "미결정");
function logEvent(kind, id, from, to) {
  const e = S.data.employees.find((x) => x.employee_id === id);
  S.log.push({ at: new Date(), kind, id, name: e ? empName(e) : id, from: String(from ?? ""), to: String(to ?? "") });
}
const locked = () => { if (S.signed) { toast("확정된 명단입니다 · 확정 해제 후 바꿀 수 있습니다"); return true; } return false; };
function setDecision(id, include) {
  if (locked()) return;
  const cur = dec(id), next = cur.include === include ? null : include;
  S.decisions.set(id, { ...cur, include: next });
  logEvent("면담 결정", id, choice(cur.include), choice(next));
  S.dirty = true;
}

/* ---------- 셸·라우팅 ---------- */
function go(view) {
  if (location.hash.slice(1) !== view) { location.hash = view; return; }
  route();
}
let firstRoute = true, enterTimer;
function route() {
  setStatus("");
  let view = location.hash.slice(1) || "load";
  if (!VIEWS[view]) view = "load";
  if (VIEWS[view].needs && !S.data) {
    // ponytail: 데이터 없이 메뉴를 누르면 데모로 바로 채워 해당 화면을 연다
    const want = view; view = "load";
    if (!S.loading) { S.loading = true; load(api("/api/demo"), "데모 · 한빛제조 (가상)", want).finally(() => { S.loading = false; }); }
  }
  S.view = view;
  const v = VIEWS[view];
  for (const a of document.querySelectorAll(".lnb a")) {
    if (a.dataset.view === view) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  for (const sec of document.querySelectorAll(".view")) { sec.hidden = sec.dataset.for !== view; sec.classList.toggle("enter", !sec.hidden); }
  clearTimeout(enterTimer); // 들어온 직후의 그리기만 애니메이션
  enterTimer = setTimeout(() => document.querySelector(".view.enter")?.classList.remove("enter"), 400);
  $("page-title").textContent = v.title;
  $("crumb").textContent = `성과평가 › 평가 보정`;
  document.title = `${v.title} · Rater Calibration Lens`;
  $("cond").hidden = !v.cond;
  $("cond-review").hidden = !v.condReview;
  $("cond").classList.toggle("is-review", !!v.condReview);
  S.sheet = false;
  if (MOBILE.matches) setLnb(false);
  $("main").scrollTop = 0;
  render();
  if (S.pendingNotes) { setStatus("데이터 확인 필요", "warn", S.pendingNotes); S.pendingNotes = null; }
  if (!firstRoute) $("page-title").focus({ preventScroll: true });
  firstRoute = false;
}
function renderActions() {
  const L = S.data ? lists() : null;
  const btn = (label, fn, opts = {}) => h("button", { type: "button", class: `btn${opts.primary ? " primary" : ""}`, onclick: fn }, opts.icon ? icon(opts.icon) : null, label);
  const a = {
    summary: [btn("검토 기록", exportLog, { icon: "download" }), btn("검토 시작", () => go("review"), { primary: true, arrow: true })],
    review: [btn("검토 기록", exportLog, { icon: "download" }), btn(L?.open ? `최종 명단 (미결정 ${L.open})` : "최종 명단", () => go("final"), { primary: !L?.open, arrow: true })],
    final: [btn("인쇄", () => window.print(), { icon: "print" }), btn("최종 명단 엑셀", exportFinal, { primary: true, icon: "download" })],
  }[S.view] || [];
  $("page-actions").replaceChildren(...a);
}
function fillConditions() {
  const d = S.data;
  $("model").replaceChildren(...d.models.map((m) => {
    const o = h("option", { value: m.model, disabled: m.status === "failed" }, MODEL_LABEL[m.model] + (m.status === "failed" ? " (산출 불가)" : ""));
    o.selected = m.model === S.model; return o;
  }));
  const opt = (v, label) => h("option", { value: v }, label);
  const depts = [...new Set(d.employees.map((e) => e.department))].sort();
  $("f-dept").replaceChildren(opt("", "전체"), ...depts.map((x) => opt(x, x)));
  $("f-rater").replaceChildren(opt("", "전체"), ...d.models.find((m) => m.status !== "failed").raters.map((r) => opt(r.rater_id, r.rater_name ? `${r.rater_name} (${r.rater_id})` : r.rater_id)));
  $("cap").max = d.profile.n;
}
function render() {
  if (S.data) {
    const n = S.data.profile.n;
    $("cap").value = S.k;
    $("model").value = S.model;
    $("cap").disabled = $("model").disabled = !!S.signed; // 확정 후 조건이 바뀌면 명단이 달라지므로 잠금
    keepFocus(() => $("presets").replaceChildren(...[0.1, 0.2, 0.3].map((p) => {
      const v = Math.round(n * p);
      return h("button", { type: "button", "aria-pressed": String(S.k === v), "data-fid": `preset:${p}`, title: `${v}명`, disabled: !!S.signed, onclick: () => { S.k = v; render(); } }, `${Math.round(p * 100)}%`);
    })));
    for (const [id, key] of [["f-kind", "kind"], ["f-dept", "dept"], ["f-rater", "rater"], ["f-state", "state"], ["f-q", "q"]]) $(id).value = S.f[key];
    const active = Object.values(S.f).filter(Boolean).length;
    $("more-filters").textContent = active ? `상세 필터 · ${active}` : "상세 필터";
  }
  const fn = { summary: renderSummary, review: renderReview, raters: renderRaters, scores: renderScores, final: renderFinal, impact: renderImpact, quality: renderQuality, evidence: renderEvidence }[S.view];
  if (fn) fn();
  renderActions();
  renderShell();
}
function renderShell() {
  $("done-load").classList.toggle("on", !!S.data);
  $("save-work").hidden = !S.data;
  if (!S.data) {
    $("statusbar").textContent = "데이터 없음";
    $("lnb-foot").textContent = "데이터는 이 브라우저에만 있고 새로고침하면 초기화됩니다";
    return;
  }
  const L = lists(), d = S.data;
  $("b-review").textContent = L.open || "";
  $("done-review").classList.toggle("on", L.changed.length > 0 && !L.open);
  $("b-final").textContent = L.finalRows.length;
  $("b-edits").textContent = S.edits.size || "";
  $("lnb-foot").textContent = S.dirty ? "저장하지 않은 작업이 있습니다 · 상단 '작업 저장'으로 파일에 남기세요" : "데이터는 이 브라우저에만 있습니다 · 작업 파일로 이어서 할 수 있습니다";
  const sep = () => h("span", { class: "sep" });
  fill($("statusbar"), 
    h("span", {}, h("b", {}, S.source)), sep(),
    h("span", { class: "sb-wide" }, `대상 ${d.profile.n.toLocaleString()}명 · 평가자 ${d.profile.raters}명`), h("span", { class: "sep sb-wide" }),
    h("span", {}, "면담 ", h("b", {}, `${S.k}명`), h("span", { class: "sb-wide" }, ` · ${MODEL_LABEL[S.model]}`)), sep(),
    h("span", {}, "검토 ", h("b", {}, `${L.decided.length}/${L.changed.length}`)),
    L.noReason.length ? h("span", { class: "warn" }, `사유 미입력 ${L.noReason.length}`) : null, sep(),
    h("span", {}, "최종 명단 ", h("b", {}, `${L.finalRows.length}명`)),
    S.edits.size ? sep() : null, S.edits.size ? h("span", {}, "점수 수정 ", h("b", {}, `${S.edits.size}건`)) : null,
  );
}


/* ---------- 근거 데이터 ---------- */
async function ensureEvidence() {
  if (S.evidence) return true;
  try {
    const r = await api("/api/evidence");
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const j = await r.json();
    if (!Array.isArray(j.rows)) throw new Error("형식 오류");
    S.evidence = j;
    return true;
  } catch (err) {
    S.evidenceError = err.message;
    return false;
  }
}
const nearest = (arr, v) => arr.reduce((a, b) => (Math.abs(b - v) < Math.abs(a - v) ? b : a));
const pp = (x) => `${signed(x * 100, 2)}%p`;

// 적용 판단: 평가자 배정 방식에 맞는 가상 조건의 Δ 판정을 따른다.
// 추정 평가자 SD가 두 가상 조건 사이면 둘 다 "개선"일 때만 참고 가능(더 나쁜 쪽을 근거로 표시).
const bracket = (v) => (v < 0.075 ? [0] : v <= 0.15 ? [0.15] : v >= 0.35 ? [0.35] : [0.15, 0.35]);
async function renderVerdict() {
  // 판정은 계획서대로 기본 통제모형·500명 조건에 고정. 선택한 보정 방식과 무관하다.
  const box = $("verdict"), m = S.data.models.find((x) => x.model === "baseline"), n = S.data.profile.n;
  const card = (kind, title, body, extra) => fill(box, h("div", { class: `verdict-in ${kind}` },
    h("div", { class: "v-title" }, icon(kind === "go" ? "check" : "info"), h("b", {}, title)), h("div", { class: "v-body" }, ...body), extra || null));
  const link = () => h("a", { class: "v-link", href: "#evidence" }, "판정 규칙");
  const HOLD = "일괄 보정 보류 · 원점수 명단 기준으로 검토";
  $("assign").value = S.assign;
  if (!m || m.status === "failed") { card("hold", "적용 판단 보류", ["기본 통제모형(부서·직급·근속 반영)을 산출하지 못했습니다"]); return; }
  if (m.status === "boundary_zero") { card("hold", "보정하지 않음 · 원점수 명단 유지", ["기본 통제모형에서 평가자 성향이 0으로 추정되어 보정할 차이가 없습니다"]); return; }
  const chk = S.data.assignment_check;
  const chkText = !chk ? "" : chk.flag ? `직전 성과 지표가 평가자별로 뚜렷이 다릅니다(p ${chk.p < 0.001 ? "<.001" : "= " + chk.p.toFixed(3)}). 성과 관련 배정이 의심됩니다.`
    : `직전 성과 지표는 평가자별로 뚜렷이 다르지 않습니다(p = ${chk.p.toFixed(2)}). 무작위 배정을 보장하지는 않습니다.`;
  const diag = () => (chkText ? h("span", { class: "v-detail" }, `배정 진단: ${chkText}`) : null);
  if (chk && chk.flag && S.assign === "random") { card("hold", HOLD, [h("span", {}, "무작위 배정으로 선택했지만 데이터는 그렇지 않아 보입니다. 배정 기록을 확인하기 전까지 보정을 명단에 반영하지 마세요."), diag()], link()); return; }
  if (S.assign === "performance") { card("hold", HOLD, [h("span", {}, "성과 수준에 따라 평가자를 배정했다면 보정이 평가자 차이와 함께 실제 성과 차이를 지웁니다. 가상 실험(성과순 완전 배정)에서 선정오류가 36.9% → 76.7%였습니다. 보정 목록은 확인 대상 선정에도 쓰지 마세요."), diag()], link()); return; }
  if (!(await ensureEvidence())) { card("hold", "적용 판단 보류", [`분석 근거를 불러오지 못했습니다 · ${S.evidenceError}`]); return; }
  if (S.view !== "summary") return;
  const N = 500, cut = nearest([10, 20, 30], (S.k / n) * 100), a = S.assign === "random" ? "random" : "partial_nonrandom";
  const found = bracket(m.rater_sd).map((sd) => S.evidence.rows.find((x) => x.n === N && x.rater_sd_true === sd && x.assignment === a && x.model === m.model && x.cutoff_pct === cut));
  if (found.some((x) => !x)) { card("hold", "적용 판단 보류", ["맞는 가상 조건이 없습니다"]); return; }
  const r = found.reduce((w, x) => (x.delta_mean > w.delta_mean ? x : w));
  const go = found.every((x) => x.classification === "개선");
  const where = a === "random" ? "평가자를 무작위·순환 배정했다면" : "평가자 배정이 성과와 얽혀 있다면";
  const diff = h("b", {}, `±${m.rater_sd.toFixed(2)}점`), size = `${Math.abs(r.delta_mean * 100).toFixed(1)}%p(면담 대상 ${S.k}명 중 약 ${Math.max(1, Math.round(Math.abs(r.delta_mean) * S.k))}명)`;
  // 첫 줄은 실무 언어, 근거 수치는 둘째 줄
  const plain = go
    ? [`${where} 평가자에 따른 점수 차이(`, diff, ` · 5점 만점)를 보정하면 면담 대상을 잘못 고르는 비율이 `, h("b", {}, `${size} 이상`), ` 줄었습니다 (가상 실험).`]
    : r.classification === "악화"
      ? [`${where} 이 정도 차이(`, diff, ` · 5점 만점)를 보정하면 면담 대상을 잘못 고르는 비율이 `, h("b", {}, `${size} 늘 수 있습니다`), `${found.length > 1 ? " (가상 실험 · 추정 차이가 두 가상 조건 사이라 가까운 조건 중 나쁜 쪽의 값이며 정확한 값이 아닙니다)" : " (가상 실험)"}. 점수를 고치기보다 원점수 하위 명단을 기준으로 두고, 두 명단이 다른 사람의 평가 근거를 사람이 확인하세요.`]
      : [`${where} 평가자에 따른 점수 차이(`, diff, ` · 5점 만점)를 보정해도 선정이 나아진다는 근거가 없습니다(차이가 0.1%p 미만이거나 불확실). 원점수 명단을 기준으로 바뀐 사람만 참고하세요.`];
  card(go ? "go" : "hold", go ? "보정 결과를 검토 참고 자료로 쓸 수 있음" : HOLD,
    [h("span", {}, ...plain), h("span", { class: "v-detail" }, `근거: 기본 통제모형 평가자 차이 SD ${f3(m.rater_sd)} → 가상 조건 SD ${r.rater_sd_true.toFixed(2)} · ${N.toLocaleString()}명 · ${a === "random" ? "무작위" : "부분 비무작위"} 배정 · 하위 ${cut}% · 선정오류 ${found.length > 1 ? "(두 조건 중 나쁜 쪽) " : ""}${pp(r.delta_mean)} [${signed(r.mc_low_95 * 100, 2)}, ${signed(r.mc_high_95 * 100, 2)}] · ${r.classification}`), diag()],
    link());
}

/* ---------- 조직 영향 ---------- */
const DIMS = { department: "부서", job_level: "직급", tenure: "근속" };
const tenureBand = (y) => (y < 3 ? "3년 미만" : y <= 5 ? "3~5년" : y <= 10 ? "6~10년" : "10년 초과");
function groupRates(dim) {
  const L = lists(), k = S.k, g = new Map();
  for (const e of S.data.employees) {
    const key = dim === "tenure" ? tenureBand(e.tenure_years) : e[dim];
    const r = g.get(key) || { n: 0, raw: 0, adj: 0 };
    r.n++; if (e.raw_rank <= k) r.raw++; if (e[L.key] <= k) r.adj++;
    g.set(key, r);
  }
  return [...g].map(([name, r]) => ({ name, ...r, pr: r.raw / r.n, pa: r.adj / r.n, d: (r.adj - r.raw) / r.n }));
}
function renderImpact() {
  const dim = S.impactDim || "department", n = S.data.profile.n, all = S.k / n;
  keepFocus(() => $("impact-dim").replaceChildren(...Object.entries(DIMS).map(([v, label]) =>
    h("button", { type: "button", "aria-pressed": String(dim === v), "data-fid": `dim:${v}`, onclick: () => { S.impactDim = v; renderImpact(); } }, label))));
  const rows = groupRates(dim).sort((a, b) => b.d - a.d || b.n - a.n);
  const up = rows[0], down = rows[rows.length - 1];
  const maxD = rows.reduce((a, r) => Math.max(a, Math.abs(r.d)), 0);
  fill($("impact-lead"),
    h("dl", {}, h("dt", {}, "전체 선정률"), h("dd", {}, `${(all * 100).toFixed(1)}%`), h("div", { class: "f-sub" }, `${n.toLocaleString()}명 중 ${S.k}명`)),
    h("dl", {}, h("dt", {}, "보정 후 가장 많이 오른 그룹"), h("dd", { class: "up" }, up.d > 0 ? `${up.name} ${pp(up.d)}` : "없음"), h("div", { class: "f-sub" }, up.d > 0 ? `${up.raw}명 → ${up.adj}명 · ${up.n}명 중` : "")),
    h("dl", {}, h("dt", {}, "보정 후 가장 많이 내린 그룹"), h("dd", { class: "down" }, down.d < 0 ? `${down.name} ${pp(down.d)}` : "없음"), h("div", { class: "f-sub" }, down.d < 0 ? `${down.raw}명 → ${down.adj}명 · ${down.n}명 중` : "")));
  $("impact-meta").textContent = `${DIMS[dim]}별 ${rows.length}개 · 그룹 차이 최대 ${(maxD * 100).toFixed(1)}%p${dim === "department" ? " · 부서를 누르면 검토 대상" : ""}`;
  const max = Math.max(all * 2, ...rows.map((r) => Math.max(r.pr, r.pa))) * 1.05;
  const pos = (x) => `${(x / max) * 100}%`;
  $("impact-body").replaceChildren(...rows.map((r) => {
    const open = dim === "department" ? () => { S.f = { kind: "", dept: r.name, rater: "", state: "", q: "" }; go("review"); } : null;
    const lo = Math.min(r.pr, r.pa), hi = Math.max(r.pr, r.pa);
    return h("tr", open ? { tabindex: "0", onclick: open, onkeydown: activate(open) } : { class: "static" },
      h("th", { scope: "row", class: "c-person" }, r.name, r.n < 20 ? h("span", { class: "pill line small" }, "인원 적음") : null),
      h("td", { class: "num", "data-label": "인원" }, r.n),
      h("td", { class: "c-bar" }, h("div", { class: "dumb", role: "img", "aria-label": `원점수 ${(r.pr * 100).toFixed(1)}%, 보정 ${(r.pa * 100).toFixed(1)}%` },
        h("i", { class: "avg", style: `left:${pos(all)}` }),
        h("i", { class: `seg ${r.d > 0 ? "up" : r.d < 0 ? "down" : ""}`, style: `left:${pos(lo)};width:calc(${pos(hi)} - ${pos(lo)})` }),
        h("i", { class: "dot raw", style: `left:${pos(r.pr)}` }), h("i", { class: `dot adj ${r.d > 0 ? "up" : r.d < 0 ? "down" : ""}`, style: `left:${pos(r.pa)}` }))),
      h("td", { class: "num", "data-label": "원점수" }, `${(r.pr * 100).toFixed(1)}%`, h("span", { class: "person-sub" }, ` ${r.raw}명`)),
      h("td", { class: "num", "data-label": "보정" }, `${(r.pa * 100).toFixed(1)}%`, h("span", { class: "person-sub" }, ` ${r.adj}명`)),
      h("td", { class: `num ${r.d > 0 ? "lean-up" : r.d < 0 ? "lean-down" : "muted"}`, "data-label": "차이" }, r.d ? pp(r.d) : "0"));
  }));
}

/* ---------- 데이터 진단 ---------- */
function renderQuality() {
  const d = S.data, emp = d.employees, n = d.profile.n, k = S.k;
  const sc = emp.map((e) => e.rating_score), mean = sc.reduce((a, b) => a + b, 0) / n;
  const sd = Math.sqrt(sc.reduce((a, b) => a + (b - mean) ** 2, 0) / (n - 1));
  const ceil = sc.filter((x) => x >= 5).length;
  const cutScore = emp.find((e) => e.raw_rank === k)?.rating_score ?? Math.max(...sc); // k가 범위를 벗어나면 최고점
  const ties = emp.filter((e) => e.rating_score === cutScore), tiesIn = ties.filter((e) => e.raw_rank <= k).length;
  const split = tiesIn > 0 && tiesIn < ties.length; // 같은 점수가 경계 안팎으로 갈림 → 사번 순으로 정해진 사람 있음
  fill($("quality-lead"),
    h("dl", {}, h("dt", {}, "평균 점수"), h("dd", {}, f2(mean)), h("div", { class: "f-sub" }, `표준편차 ${f2(sd)} · ${n.toLocaleString()}명`)),
    h("dl", {}, h("dt", {}, "5점 상한"), h("dd", {}, `${ceil}명`), h("div", { class: "f-sub" }, `${((ceil / n) * 100).toFixed(1)}% · 높을수록 상위권 구분이 어려움`)),
    h("dl", {}, h("dt", {}, "평가자당 인원"), h("dd", {}, d.profile.min_per_rater === d.profile.max_per_rater ? `${d.profile.min_per_rater}명` : `${d.profile.min_per_rater}~${d.profile.max_per_rater}명`), h("div", { class: "f-sub" }, `평가자 ${d.profile.raters}명 · 5명 미만이면 성향 추정 불안정`)),
    h("dl", {}, h("dt", {}, "면담 경계 동점"), h("dd", {}, split ? `${ties.length}명` : "없음"), h("div", { class: "f-sub" }, split ? `${f2(cutScore)}점 동점 중 ${tiesIn}명만 포함 · 사번 순으로 정함` : `경계 점수 ${f2(cutScore)}점 · 갈리는 동점 없음`)));

  // 분포: 0.25점 구간
  const W = 640, H = 300, ml = 44, mr = 12, mt = 16, mb = 40, pw = W - ml - mr, ph = H - mt - mb;
  const bins = Array.from({ length: 16 }, (_, i) => ({ lo: 1 + i * 0.25, c: 0, inK: 0 }));
  // 1~5 밖 점수는 양 끝 구간에 넣는다
  for (const e of emp) { const b = bins[Math.max(0, Math.min(15, Math.floor((e.rating_score - 1) / 0.25)))]; b.c++; if (e.raw_rank <= k) b.inK++; }
  const top = Math.max(...bins.map((b) => b.c)), X = (v) => ml + ((v - 1) / 4) * pw, Y = (c) => mt + ph - (c / top) * ph;
  const bw = pw / 16;
  fill($("hist"),
    ...[0, 0.5, 1].map((t) => s("g", {}, s("line", { x1: ml, x2: ml + pw, y1: Y(top * t), y2: Y(top * t), class: "grid-l h" }),
      s("text", { x: ml - 8, y: Y(top * t) + 4, class: "axis-t", "text-anchor": "end" }, String(Math.round(top * t))))),
    ...bins.map((b, i) => s("g", {},
      s("rect", { x: ml + i * bw + 2, y: Y(b.c), width: bw - 4, height: mt + ph - Y(b.c), class: "bar" }, s("title", {}, `${b.lo.toFixed(2)}~${(b.lo + 0.25).toFixed(2)}점 · ${b.c}명 (면담 ${b.inK}명)`)),
      b.inK ? s("rect", { x: ml + i * bw + 2, y: Y(b.inK), width: bw - 4, height: mt + ph - Y(b.inK), class: "bar in" }) : null)),
    ...[1, 2, 3, 4, 5].map((v) => s("text", { x: X(v), y: H - mb + 18, class: "axis-t", "text-anchor": "middle" }, `${v}점`)),
    cutScore != null ? s("line", { x1: X(cutScore), x2: X(cutScore), y1: mt, y2: mt + ph, class: "edge-l" }) : null,
    cutScore != null ? s("text", { x: X(cutScore) + 6, y: mt + 14, class: "edge-t" }, `면담 경계 ${f2(cutScore)}점`) : null,
    s("text", { x: ml + pw / 2, y: H - 6, class: "axis-n", "text-anchor": "middle" }, "평가 점수 (0.25점 구간) · 파란 부분은 원점수 면담 대상"));
  $("hist").setAttribute("viewBox", `0 0 ${W} ${H}`);
  $("hist-meta").textContent = `1~5점 · 원점수 하위 ${k}명 표시`;
  $("hist-desc").textContent = `평가 점수 분포. 평균 ${f2(mean)}, 면담 경계 ${f2(cutScore)}점, 5점 ${ceil}명. 구간별 인원: ` +
    bins.filter((b) => b.c).map((b) => `${b.lo.toFixed(2)}~${(b.lo + 0.25).toFixed(2)}점 ${b.c}명${b.inK ? `(면담 ${b.inK})` : ""}`).join(", ");

  const ok = d.models.filter((m) => m.status !== "failed");
  const checks = [
    ["필수 열·결측·중복", "통과", "good"],
    ["평가자당 최소 인원", `${d.profile.min_per_rater}명`, d.profile.min_per_rater >= 5 ? "good" : "warn"],
    ["5점 상한 비율", `${((ceil / n) * 100).toFixed(1)}%`, ceil / n < 0.1 ? "good" : "warn"],
    ["보정 모형 수렴", `${ok.length}/${d.models.length}`, ok.length === d.models.length ? "good" : "warn"],
    ["평가자 차이 경계(0) 추정", d.models.some((m) => m.status === "boundary_zero") ? "있음" : "없음", d.models.some((m) => m.status === "boundary_zero") ? "warn" : "good"],
    ["면담 경계에서 갈리는 동점", split ? `${ties.length}명` : "없음", split ? "warn" : "good"],
    ...d.warnings.map((w) => [w, "", "warn"]),
  ];
  $("check-body").replaceChildren(...checks.map(([label, v, st]) => h("tr", {}, h("th", { scope: "row" }, label), h("td", { class: "num" }, v),
    h("td", {}, h("span", { class: `pill ${st === "good" ? "green" : "orange"}` }, st === "good" ? "정상" : "확인")))));

  $("fit-body").replaceChildren(...d.models.map((m) => {
    if (m.status === "failed") return h("tr", {}, h("th", { scope: "row" }, MODEL_LABEL[m.model]), h("td", { colspan: 6 }, h("span", { class: "pill red" }, "산출 불가")));
    const key = `rank_${m.model}`, overlap = emp.filter((e) => e.raw_rank <= k && e[key] <= k).length;
    return h("tr", { class: m.model === S.model ? "current" : "" },
      h("th", { scope: "row" }, MODEL_LABEL[m.model], m.model === S.model ? h("span", { class: "pill blue small" }, "선택") : null),
      h("td", {}, h("span", { class: `pill ${m.status === "ok" ? "green" : "orange"}` }, m.status === "ok" ? `수렴 · ${m.optimizer}` : "평가자 차이 0")),
      h("td", { class: "num" }, f3(m.rater_sd)), h("td", { class: "num" }, f3(Math.sqrt(m.residual_variance))), h("td", { class: "num" }, f3(m.icc)),
      h("td", { class: "num" }, `${m.raters.filter((r) => r.clear).length}명`),
      h("td", { class: "num" }, `${(((k - overlap) / k) * 100).toFixed(1)}%`));
  }));
}


/* ---------- 검토 이력 ---------- */
const fmtTime = (d) => `${d.getMonth() + 1}/${d.getDate()} ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
function renderHistory() {
  $("h-count").textContent = S.log.length ? `${S.log.length}건 · 최근순` : "기록 없음";
  $("h-export").disabled = !S.log.length;
  const rows = [...S.log].reverse().slice(0, 100);
  $("history-body").replaceChildren(...(rows.length ? rows.map((r) => h("tr", {},
    h("td", { class: "num muted" }, fmtTime(r.at)), h("td", {}, r.kind), h("td", {}, r.id ? `${r.name} (${r.id})` : "–"),
    h("td", {}, r.from ? h("span", { class: "was" }, r.from) : null, r.from ? " → " : "", h("b", {}, r.to || "–")))) :
    [h("tr", { class: "empty-row" }, h("td", { colspan: 4 }, "결정·사유·점수를 바꾸면 여기에 남습니다"))]));
}
function exportHistory() {
  download(`검토이력_${stamp()}.csv`, ["시각", "구분", "사번", "이름", "변경 전", "변경 후"],
    S.log.map((r) => [r.at.toISOString(), r.kind, r.id, r.name, r.from, r.to]));
}

/* ---------- 평가자 점수 분포 히트맵 (Leapsome 히트맵 · 관리자별 분포 비교 참고) ---------- */
const BANDS = [[-Infinity, 3, "3.0 미만"], [3, 3.5, "3.0~3.5"], [3.5, 4, "3.5~4.0"], [4, 4.5, "4.0~4.5"], [4.5, Infinity, "4.5 이상"]];
function renderHeat() {
  const m = model(), k = S.k, by = new Map();
  for (const e of S.data.employees) {
    const r = by.get(e.rater_id) || { n: 0, sum: 0, low: 0, b: BANDS.map(() => 0) };
    r.n++; r.sum += e.rating_score; if (e.raw_rank <= k) r.low++;
    r.b[BANDS.findIndex(([lo, hi]) => e.rating_score >= lo && e.rating_score < hi)]++;
    by.set(e.rater_id, r);
  }
  const all = { n: 0, sum: 0, low: 0, b: BANDS.map(() => 0) };
  for (const r of by.values()) { all.n += r.n; all.sum += r.sum; all.low += r.low; r.b.forEach((c, i) => { all.b[i] += c; }); }
  const clearIds = new Set((S.data.models.find((x) => x.model === "baseline" && x.status !== "failed") || m).raters.filter((r) => r.clear).map((r) => r.rater_id));
  const cell = (c, n) => { const pct = n ? c / n : 0;
    return h("td", { class: "num heat", style: `background:rgba(43,98,217,${(Math.min(pct / 0.6, 1) * 0.5).toFixed(3)})` }, c ? `${Math.round(pct * 100)}%` : "–"); };
  const row = (name, sub, r, cls = "") => h("tr", { class: cls },
    h("th", { scope: "row" }, name, sub ? h("span", { class: "person-sub" }, ` ${sub}`) : null),
    h("td", { class: "num" }, r.n), ...r.b.map((c) => cell(c, r.n)),
    h("td", { class: "num" }, f2(r.sum / r.n)), h("td", { class: "num" }, r.low ? `${r.low}명` : "–"));
  $("heat-head").replaceChildren(h("tr", {}, h("th", { scope: "col" }, "평가자"), h("th", { scope: "col", class: "num" }, "인원"),
    ...BANDS.map(([, , label]) => h("th", { scope: "col", class: "num" }, label)), h("th", { scope: "col", class: "num" }, "원평균"), h("th", { scope: "col", class: "num" }, "원점수 면담")));
  $("heat-body").replaceChildren(row("전체", "", all, "total"),
    ...[...by].sort((a, b) => a[1].sum / a[1].n - b[1].sum / b[1].n).map(([id, r]) =>
      row(raterName(id), clearIds.has(id) ? "· 기준 확인 권고" : id, r, clearIds.has(id) ? "flag" : "")));
}

/* ---------- 면담 운영 ---------- */
function opsPlan(rows) {
  const hrbp = Math.min(20, Math.max(1, S.ops.hrbp)), weeks = Math.min(26, Math.max(1, S.ops.weeks));
  const per = Math.ceil(rows.length / (hrbp * weeks)); // HRBP 1인 주당 건수
  const names = "ABCDEFGHIJKLMNOPQRST";
  return { hrbp, weeks, per, at: (i) => ({ week: Math.floor(i / (hrbp * per)) + 1, who: `HRBP ${names[i % hrbp]}` }) };
}

/* ---------- 요약 ---------- */
function renderSummary() {
  renderVerdict();
  const d = S.data, m = model(), L = lists(), n = d.profile.n;
  $("t-k").replaceChildren(`${S.k}`, h("small", {}, `/ ${n}명`));
  $("t-k-sub").textContent = `하위 ${(S.k / n * 100).toFixed(0)}% · HRBP 면담 가능 규모`;
  $("t-both").replaceChildren(`${L.both.length}`, h("small", {}, "명"));
  $("t-changed").replaceChildren(`${L.changed.length}`, h("small", {}, "명"));
  const ck = `incl_${nearest([10, 20, 30], (S.k / S.data.profile.n) * 100)}`;
  const sure = L.entered.filter((e) => e[ck] >= 0.8).length + L.left.filter((e) => e[ck] != null && e[ck] <= 0.2).length;
  $("t-changed-sub").textContent = `새로 포함 ${L.entered.length} · 제외 ${L.left.length} · 교체율 ${(L.entered.length / S.k * 100).toFixed(1)}%` + (S.data.employees[0] && S.data.employees[0][ck] != null ? ` · 확실한 변경 ${sure}명부터 확인` : "");
  $("t-done").replaceChildren(`${L.decided.length}`, h("small", {}, `/ ${L.changed.length}`));
  $("t-bar").style.width = L.changed.length ? `${L.decided.length / L.changed.length * 100}%` : "100%";
  renderBoard(L);

  const moves = changeCountByRater(L);
  const max = Math.max(...m.raters.map((r) => Math.abs(r.effect)), 1e-9);
  $("top-raters").replaceChildren(...[...m.raters].sort((a, b) => Math.abs(b.effect) - Math.abs(a.effect)).slice(0, 6).map((r) => {
    const w = (Math.abs(r.effect) / max) * 50;
    const open = () => { S.f = { ...S.f, rater: r.rater_id, dept: "" }; go("review"); };
    return h("li", { tabindex: "0", onclick: open, onkeydown: activate(open) },
      raterCell(r.rater_id),
      h("div", { class: "mini-lean", "aria-hidden": "true" }, h("span", { class: r.effect >= 0 ? "up" : "down", style: r.effect >= 0 ? `left:50%;width:${w}%` : `left:${50 - w}%;width:${w}%` })),
      h("span", { class: "moves" }, moves[r.rater_id] ? `변동 ${moves[r.rater_id]}` : "–"));
  }));

  const byDept = new Map();
  for (const e of d.employees) {
    const r = byDept.get(e.department) || { raw: 0, in: 0, out: 0 };
    if (e.raw_rank <= S.k) r.raw++;
    byDept.set(e.department, r);
  }
  for (const e of L.entered) byDept.get(e.department).in++;
  for (const e of L.left) byDept.get(e.department).out++;
  $("dept-body").replaceChildren(...[...byDept].sort((a, b) => (b[1].in + b[1].out) - (a[1].in + a[1].out)).map(([dept, r]) => {
    const open = () => { S.f = { ...S.f, dept, rater: "" }; go("review"); };
    return h("tr", { tabindex: "0", style: "cursor:pointer", onclick: open, onkeydown: activate(open) },
      h("th", { scope: "row" }, dept), h("td", { class: "num" }, r.raw),
      h("td", { class: "num" }, r.in ? h("span", { class: "pill blue" }, `+${r.in}`) : "–"),
      h("td", { class: "num" }, r.out ? h("span", { class: "pill orange" }, `−${r.out}`) : "–"));
  }));
  $("tech-body").textContent = `평가자 SD ${f3(m.rater_sd)} · ICC ${f3(m.icc)} · Spearman ρ ${f3(m.cutoffs["20"].spearman)} · ${m.formula} + (1 | rater_id), REML · optimizer ${m.optimizer}`;
}
function changeCountByRater(L) {
  const c = {};
  for (const { e } of L.changed) c[e.rater_id] = (c[e.rater_id] || 0) + 1;
  return c;
}

// 보정 보드: x = 원점수 순위, y = 보정 순위. 면담 경계 k로 네 칸.
function renderBoard(L) {
  const narrow = $("board").clientWidth > 0 && $("board").clientWidth < 520;
  const W = narrow ? 360 : 640, H = narrow ? 340 : 380, ml = narrow ? 52 : 66, mr = narrow ? 20 : 18, mt = 16, mb = 48, k = S.k, n = S.data.profile.n;
  const D = Math.min(n, Math.round(k * 2));
  const pw = W - ml - mr, ph = H - mt - mb;
  const X = (r) => ml + ((Math.min(r, D) - 1) / (D - 1)) * pw;
  const Y = (r) => mt + ((Math.min(r, D) - 1) / (D - 1)) * ph;
  const xk = X(k + 0.5), yk = Y(k + 0.5);
  const svg = $("board");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const key = L.key;
  const pts = S.data.employees.filter((e) => e.raw_rank <= D || e[key] <= D);
  const kind = (e) => (e.raw_rank <= k && e[key] <= k ? "both" : e[key] <= k ? "in" : e.raw_rank <= k ? "out" : "none");
  const q = (x, y, label, count, color, anchor = "start") => s("g", {},
    s("text", { x, y, class: "q", fill: color, "text-anchor": anchor }, label),
    count === "" ? null : s("text", { x, y: y + (narrow ? 24 : 30), class: "q-n", fill: color, "text-anchor": anchor, dy: narrow ? 2 : 4 }, String(count), s("tspan", { class: "q-u" }, "명")));
  const ticks = [...new Set(narrow ? [1, k, D] : [1, Math.round(k / 2), k, Math.round(k * 1.5), D])].filter((t) => t <= D).map((t) => [t, X(t), Y(t)]);
  const open = (e) => { S.sel = e.employee_id; S.f = { kind: "", dept: "", rater: "", state: "", q: "" }; go("review"); };
  const zoneLink = (kind, label) => { const f = () => { S.sel = null; S.f = { kind, dept: "", rater: "", state: "", q: "" }; go("review"); };
    return { tabindex: "0", role: "button", "aria-label": label, onclick: f, onkeydown: activate(f) }; };
  const ends = Math.min(D, n);
  fill(svg,
    // 네 칸 바탕: 그대로 포함 · 새로 포함(강조) · 제외 · 명단 밖
    s("rect", { x: ml, y: mt, width: xk - ml, height: yk - mt, class: "zone-both" }),
    s("rect", { x: xk, y: mt, width: ml + pw - xk, height: yk - mt, class: "zone-in zone-link", ...zoneLink("in", `보정 후 새로 포함 ${L.entered.length}명 검토하기`) }),
    s("rect", { x: ml, y: yk, width: xk - ml, height: mt + ph - yk, class: "zone-out zone-link", ...zoneLink("out", `보정 후 제외 ${L.left.length}명 검토하기`) }),
    s("rect", { x: xk, y: yk, width: ml + pw - xk, height: mt + ph - yk, class: "zone-none" }),
    ...ticks.map(([, x, y]) => s("g", {},
      s("line", { x1: x, x2: x, y1: mt, y2: mt + ph, class: "grid-l" }),
      s("line", { x1: ml, x2: ml + pw, y1: y, y2: y, class: "grid-l" }))),
    s("rect", { x: ml, y: mt, width: pw, height: ph, fill: "none", class: "frame-l" }),
    // 대각선: 순위가 그대로인 자리
    s("line", { x1: X(1), y1: Y(1), x2: X(ends), y2: Y(ends), class: "diag-l" }),
    narrow ? null : s("text", { x: X(ends) - 6, y: Y(ends) - 8, class: "axis-t", "text-anchor": "end", transform: `rotate(${(Math.atan2(ph, pw) * 180) / Math.PI} ${X(ends) - 6} ${Y(ends) - 8})` }, "순위 변화 없음"),
    ...ticks.map(([t, x]) => s("text", { x, y: H - mb + 18, class: t === k ? "axis-t k" : "axis-t", "text-anchor": "middle" }, `${t}위`)),
    ...ticks.map(([t, , y]) => s("text", { x: ml - 8, y: y + 4, class: t === k ? "axis-t k" : "axis-t", "text-anchor": "end" }, `${t}위`)),
    s("text", { x: ml + pw / 2, y: H - 6, class: "axis-n", "text-anchor": "middle" }, narrow ? "원점수 순위 →" : "원점수 순위 →  (1위 = 최하위)"),
    s("text", { x: 14, y: mt + ph / 2, class: "axis-n", "text-anchor": "middle", transform: `rotate(-90 14 ${mt + ph / 2})` }, "보정 순위 →"),
    s("line", { x1: xk, x2: xk, y1: mt, y2: mt + ph, class: "edge-l" }),
    s("line", { x1: ml, x2: ml + pw, y1: yk, y2: yk, class: "edge-l" }),
    s("text", { x: xk + 6, y: mt + ph - 8, class: "edge-t" }, `면담 경계 ${k}위`),
    // 이동선: 대각선(순위 그대로) 자리에서 보정 순위까지
    ...pts.map((e) => {
      const kd = kind(e);
      return kd === "in" || kd === "out" ? s("line", { x1: X(e.raw_rank), y1: Y(e.raw_rank), x2: X(e.raw_rank), y2: Y(e[key]), class: `mv ${kd}` }) : null;
    }),
    ...pts.map((e) => {
      const kd = kind(e);
      if (kd === "none") return null;
      const attrs = { cx: X(e.raw_rank), cy: Y(e[key]), r: kd === "both" ? 4 : 6, class: kd };
      if (kd !== "both") Object.assign(attrs, { tabindex: "0", role: "button", "aria-label": `${empName(e)} ${e.raw_rank}위에서 ${e[key]}위`, onclick: () => open(e), onkeydown: activate(() => open(e)) });
      return s("circle", attrs, s("title", {}, `${empName(e)} (${e.employee_id}) · 원점수 ${e.raw_rank}위 → 보정 ${e[key]}위`));
    }),
    q(ml + 12, mt + 22, "그대로 포함", L.both.length, "#44506a"),
    q(ml + pw - 12, mt + 22, "보정 후 새로 포함", L.entered.length, "#1d4fb8", "end"),
    q(ml + 12, mt + ph - (narrow ? 38 : 44), "보정 후 제외", L.left.length, "#a35200"),
    q(ml + pw - 12, yk + 22, "명단 밖", "", "#5b6578", "end"),
  );
  $("board-desc").textContent = `면담 경계 ${k}위 기준 그대로 포함 ${L.both.length}명, 보정 후 새로 포함 ${L.entered.length}명, 보정 후 제외 ${L.left.length}명`;
}

/* ---------- 검토 ---------- */
function filtered(L) {
  const { kind, dept, rater, state, q } = S.f;
  const ql = q.toLowerCase();
  return L.changed.filter(({ t, e }) => {
    const st = dec(e.employee_id);
    if (kind && t !== kind) return false;
    if (dept && e.department !== dept) return false;
    if (rater && e.rater_id !== rater) return false;
    if (ql && !e.employee_id.toLowerCase().includes(ql) && !(e.employee_name || "").includes(q)) return false;
    if (state === "open" && st.include != null) return false;
    if (state === "done" && st.include == null) return false;
    if (state === "noreason" && !(st.include != null && !st.reason.trim())) return false;
    if (state === "sure") { const p = e[`incl_${nearest([10, 20, 30], (S.k / S.data.profile.n) * 100)}`]; if (p == null || !(t === "in" ? p >= 0.8 : p <= 0.2)) return false; }
    return true;
  });
}
function moveStrip(e, key, big = false) {
  const n = S.data.profile.n, k = S.k;
  const max = Math.min(n, Math.max(k * 2, e.raw_rank, e[key]) + 5);
  const pos = (r) => `${((Math.min(r, max) - 1) / (max - 1)) * 100}%`;
  const a = e.raw_rank, b = e[key], lo = Math.min(a, b), hi = Math.max(a, b);
  return h("div", { class: `move${big ? " lg" : ""}`, role: "img", "aria-label": `원점수 ${a}위에서 보정 ${b}위, 면담 경계 ${k}위` },
    h("div", { class: "track" }), h("div", { class: "zone", style: `width:${pos(k)}` }),
    h("div", { class: "span", style: `left:${pos(lo)};width:calc(${pos(hi)} - ${pos(lo)})` }),
    h("div", { class: "boundary", style: `left:${pos(k)}` }),
    h("div", { class: "p raw", style: `left:${pos(a)}` }), h("div", { class: "p adj", style: `left:${pos(b)}` }),
    big ? h("div", { class: "scale" }, h("span", {}, "1위"), h("span", {}, `경계 ${k}위`), h("span", {}, `${max}위`)) : null);
}
function decideButtons(id, size = "") {
  const st = dec(id);
  const b = (val, label, cls, ic) => h("button", {
    type: "button", class: cls, "aria-pressed": String(st.include === val), "data-fid": `dec:${size}:${id}:${cls}`, disabled: !!S.signed,
    onclick: (ev) => { ev.stopPropagation(); setDecision(id, val); keepFocus(render, reviewFallback); pop(`dec:${size}:${id}:${cls}`); },
  }, icon(ic), label);
  return h("div", { class: `decide${size ? " lg" : ""}`, role: "group", "aria-label": "면담 포함 여부" }, b(true, "포함", "inc", "check"), b(false, "제외", "exc", "x"));
}
function renderReview() {
  const L = lists(), m = model(), rows = filtered(L);
  $("r-count").textContent = rows.length === L.changed.length ? `${rows.length}명` : `${rows.length}명 / 전체 ${L.changed.length}명`;
  const ids = rows.map(({ e }) => e.employee_id);
  for (const id of [...S.checked]) if (!ids.includes(id)) S.checked.delete(id);
  $("bulk").hidden = !S.checked.size;
  $("r-checked").textContent = `${S.checked.size}명 선택`;
  const all = $("ck-all");
  all.checked = rows.length > 0 && S.checked.size === rows.length;
  all.indeterminate = S.checked.size > 0 && S.checked.size < rows.length;
  const b = $("boundary");
  b.hidden = m.status !== "boundary_zero";
  b.textContent = "평가자 성향이 0으로 추정되어 보정 명단이 원점수 명단과 같습니다";

  if (!S.sel || !ids.includes(S.sel)) S.sel = ids[0] ?? null;
  const select = (id) => {
    S.sel = id;
    if (SHEET.matches) { S.sheet = true; renderReview(); setTimeout(() => $("sheet-close")?.focus(), 0); return; }
    keepFocus(renderReview);
  };
  keepFocus(() => {
    $("review-body").replaceChildren(...(rows.length ? rows.map(({ t, e }) => {
      const id = e.employee_id, st = dec(id);
      const reason = st.include == null ? h("span", { class: "muted" }, "–") : st.reason.trim() ? h("span", { class: "pill green", title: st.reason }, icon("check"), "입력") : h("span", { class: "pill red" }, "미입력");
      return h("tr", { "aria-selected": String(S.sel === id), onclick: () => select(id) },
        h("td", { class: "ck c-ck" }, h("input", { type: "checkbox", "aria-label": `${empName(e)} 선택`, checked: S.checked.has(id), "data-fid": `ck:${id}`,
          onclick: (ev) => ev.stopPropagation(),
          onchange: (ev) => { ev.target.checked ? S.checked.add(id) : S.checked.delete(id); keepFocus(renderReview); } })),
        h("td", { class: "c-person" }, person(e, { button: (ev) => { ev.stopPropagation(); select(id); } })),
        h("td", { class: "c-kind" }, h("span", { class: `pill ${t === "in" ? "blue" : "orange"}` }, t === "in" ? "새로 포함" : "제외"),
          (() => { const a = agreement(e, t); return h("div", { class: `agree${a.same === a.total ? "" : " mixed"}`, title: agreeText(a) }, agreeShort(a)); })()),
        h("td", { class: "c-rater" }, raterCell(e.rater_id, false)),
        h("td", { class: "num c-score" }, f2(e.rating_score), h("span", { class: "arrow" }, "→"), h("b", {}, f2(e[`adj_${m.model}`]))),
        h("td", { class: "c-dec" }, decideButtons(id)),
        h("td", { class: "c-reason", "data-label": "사유" }, reason),
        h("td", { class: "col-move" }, moveStrip(e, L.key)));
    }) : [h("tr", { class: "empty-row" }, h("td", { colspan: 8 }, L.changed.length ? "조건에 맞는 대상이 없습니다" : "보정 전후 명단이 같아 검토할 대상이 없습니다"))]));
    renderDetail(L, rows);
  });
}
function renderDetail(L, rows) {
  const box = $("detail");
  const row = rows.find(({ e }) => e.employee_id === S.sel);
  box.classList.toggle("open", !!S.sheet && SHEET.matches && !!row);
  if (!row) { box.replaceChildren(h("div", { class: "d-empty" }, "목록에서 직원을 선택하세요")); return; }
  const { t, e } = row, id = e.employee_id, st = dec(id), m = model(), r = raterOf(e.rater_id);
  const adj = e[`adj_${m.model}`], ar = e[L.key];
  const next = () => {
    const idx = rows.findIndex(({ e: x }) => x.employee_id === id);
    const after = [...rows.slice(idx + 1), ...rows.slice(0, idx)].find(({ e: x }) => dec(x.employee_id).include == null);
    if (!after) { toast("모든 대상의 결정을 마쳤습니다"); return; }
    S.sel = after.e.employee_id;
    render();
    $("reason")?.focus();
  };
  const why = h("p", { class: "d-why" },
    "평가자 ", h("b", {}, raterName(e.rater_id)), `${topicJosa(raterName(e.rater_id))} 같은 조건 직원보다 `,
    h("b", {}, `${Math.abs(r.effect).toFixed(2)}점 ${r.effect > 0 ? "후하게" : "박하게"}`), " 평가하는 경향입니다. 보정하면 ",
    h("b", {}, `${e.raw_rank}위 → ${ar}위`), t === "in" ? `로 면담 경계(${S.k}위) 안에 들어옵니다.` : `로 면담 경계(${S.k}위) 밖으로 나갑니다.`);
  const open = L.open;
  box.replaceChildren(
    h("div", { class: "d-head" }, avatar(id, empName(e), "lg"),
      h("div", { style: "flex:1;min-width:0" }, h("div", { class: "d-name" }, empName(e)), h("div", { class: "d-sub" }, `${id} · ${e.department} · ${e.job_level}`)),
      h("span", { class: `pill ${t === "in" ? "blue" : "orange"}` }, t === "in" ? "새로 포함" : "제외"),
      h("button", { type: "button", class: "icon-btn sheet-close", id: "sheet-close", "aria-label": "상세 닫기", onclick: closeSheet }, icon("x"))),
    h("div", { class: "d-body" },
      why,
      (() => { // 평가자 효과의 추정 불확실성을 반영한 보정 후 포함 확률 (기본 통제모형)
        const p = e[`incl_${nearest([10, 20, 30], (S.k / S.data.profile.n) * 100)}`];
        if (p == null) return null;
        const sure = t === "in" ? p >= 0.8 : p <= 0.2;
        const pct = Math.round(p * 100), level = (t === "in" ? p : 1 - p) >= 0.8 ? "높음" : (t === "in" ? p : 1 - p) >= 0.5 ? "보통" : "낮음";
        const todo = level === "높음" ? "보정을 해도 거의 같은 결과입니다 · 평가 기록을 확인한 뒤 결정하세요" : level === "보통" ? "평가 기록을 확인하고, 근거가 분명할 때만 바꾸세요" : "보정 결과만으로는 바꾸지 말고 원점수 명단을 유지하세요 · 평가 기록에 뚜렷한 근거가 있을 때만 변경";
        return h("p", { class: `agree${sure ? "" : " mixed"}`, title: `보정 후 면담 경계 안에 들 확률 ${pct}%` }, `이 변경의 신뢰도 ${level} · ${todo} (경계 안에 들 확률 ${pct}%)`);
      })(),
      (() => { const a = agreement(e, t); return h("p", { class: `agree${a.same === a.total ? "" : " mixed"}` },
        a.same === a.total ? `보정 방식 ${a.total}개 모두 같은 결과 · 우선 검토` : `보정 방식 ${a.total}개 중 ${a.same}개만 같은 결과 · 평가 근거와 목표 난이도를 확인하세요`); })(),
      h("dl", { class: "d-stats" },
        h("div", {}, h("dt", {}, "원점수"), h("dd", {}, f2(e.rating_score), h("small", {}, `${e.raw_rank}위`))),
        h("div", {}, h("dt", {}, "보정점수"), h("dd", {}, f2(adj), h("small", {}, `${ar}위`))),
        h("div", {}, h("dt", {}, "면담 경계"), h("dd", {}, `${S.k}`, h("small", {}, "위")))),
      (() => { // 정원을 넘으면 경계에 가장 가까운 사람을 제외 후보로 보여 준다
        if (L.finalRows.length <= S.k) return null;
        const cand = L.finalRows.filter(({ e: x }) => x.employee_id !== id).slice(-2).reverse().map(({ e: x }) => `${empName(x)}(보정 ${x[L.key]}위)`);
        return h("p", { class: "agree mixed" }, `정원보다 ${L.finalRows.length - S.k}명 많습니다 · 제외 후보: ${cand.join(", ")}`);
      })(),
      h("p", { class: "muted", style: "margin:0 0 12px" }, "확인할 것: ① 평가 근거 기록 ② 목표 난이도·직무 차이 ③ 다른 관찰자 의견. 포함하면 정원을 맞추도록 제외할 사람을 함께 정합니다."),
      h("div", { style: "padding-bottom:16px" }, moveStrip(e, L.key, true)),
      h("div", {}, h("span", { class: "d-label", id: "dec-label" }, "면담 포함 여부"), decideButtons(id, "d")),
      h("div", {}, h("label", { class: "d-label", for: "reason" }, "사유"),
        h("input", { type: "text", id: "reason", list: "reasons", value: st.reason, placeholder: "목록에서 선택하거나 입력", "data-fid": "reason", autocomplete: "off",
          readonly: !!S.signed,
          oninput: (ev) => { if (!(id in S.snap)) S.snap[id] = dec(id).reason; S.decisions.set(id, { ...dec(id), reason: ev.target.value }); S.dirty = true; renderShell(); },
          onchange: (ev) => { if (id in S.snap && S.snap[id] !== ev.target.value) logEvent("사유", id, S.snap[id] || "(없음)", ev.target.value || "(없음)"); delete S.snap[id]; keepFocus(renderReview); },
          onkeydown: (ev) => { if (ev.key === "Enter") { ev.preventDefault(); next(); } } }))),
    h("div", { class: "d-foot" }, h("span", { class: "muted" }, (open ? `미결정 ${open}명 남음` : "모두 결정함") + ` · 최종 명단 ${L.finalRows.length}/${S.k}명`), h("span", { class: "spacer" }),
      h("button", { type: "button", class: "btn primary", onclick: next, disabled: !open }, "다음 미결정", icon("arrow"))));
}

/* ---------- 평가자 ---------- */
/* ---------- 평가 점수 입력 ---------- */
function renderScores() {
  const L = lists(), q = S.sq.trim().toLowerCase();
  const kindOf = (e) => (e.raw_rank <= S.k && e[L.key] <= S.k ? ["", "그대로 포함"] : e[L.key] <= S.k ? ["blue", "새로 포함"] : e.raw_rank <= S.k ? ["orange", "제외"] : null);
  const rows = S.data.employees
    .filter((e) => !q || e.employee_id.toLowerCase().includes(q) || (e.employee_name || "").includes(S.sq.trim()) || raterName(e.rater_id).includes(S.sq.trim()))
    .sort((a, b) => (S.edits.has(b.employee_id) - S.edits.has(a.employee_id)) || a.raw_rank - b.raw_rank);
  $("s-count").textContent = q ? `${rows.length}명 / 전체 ${S.data.profile.n}명` : `${S.data.profile.n}명 · 원점수 하위순`;
  $("s-edits").textContent = S.edits.size ? `수정 ${S.edits.size}건 · 보정 반영됨` : "수정 없음";
  $("s-reset").disabled = !S.edits.size;
  keepFocus(() => $("score-body").replaceChildren(...(rows.length ? rows.map((e) => {
    const id = e.employee_id, kd = kindOf(e), ed = S.edits.has(id);
    return h("tr", { class: ed ? "edited" : "" },
      h("td", { class: "c-person" }, person(e)),
      h("td", { class: "c-rater", "data-label": "평가자" }, raterCell(e.rater_id, false)),
      h("td", { class: "num c-input", "data-label": "평가 점수" },
        ed ? h("span", { class: "was" }, `${f2(S.edits.get(id))} →`) : null,
        h("input", { type: "number", class: "score-in", min: "1", max: "5", step: "0.01", value: f2(e.rating_score), disabled: !!S.signed, "aria-label": `${empName(e)} 평가 점수`, "data-fid": `score:${id}`,
          onchange: (ev) => setScore(e, ev.target.value), onkeydown: (ev) => { if (ev.key === "Enter") ev.target.blur(); } })),
      h("td", { class: "num c-adj", "data-label": "보정점수" }, f2(e[`adj_${S.model}`])),
      h("td", { class: "num c-rank", "data-label": "순위" }, `${e.raw_rank}위 → ${e[L.key]}위`),
      h("td", { class: "c-kind", "data-label": "면담" }, kd ? h("span", { class: `pill ${kd[0]}` }, kd[1]) : h("span", { class: "muted" }, "–")));
  }) : [h("tr", { class: "empty-row" }, h("td", { colspan: 6 }, "검색 결과가 없습니다"))])));
}

function renderRaters() {
  renderHeat();
  const m = model(), L = lists(), moves = changeCountByRater(L);
  const max = Math.max(...m.raters.map((r) => Math.abs(r.effect) + 1.96 * (r.effect_se || 0)), 1e-9);
  // 권고는 선택과 무관하게 기본 통제모형 기준 (통제 없으면 부서 차이가 평가자 성향으로 보임)
  const bm = S.data.models.find((x) => x.model === "baseline" && x.status !== "failed") || m;
  const clear = bm.raters.filter((r) => r.clear).sort((a, b) => Math.abs(b.effect) - Math.abs(a.effect));
  const callout = $("rater-callout");
  callout.hidden = m.status === "boundary_zero";
  fill(callout, clear.length
    ? [h("b", {}, `평가 기준 확인 권고 ${clear.length}명 · `), clear.map((r) => `${r.rater_name || r.rater_id}(${lean(r.effect)})`).join(", "),
      h("div", { class: "muted" }, "기본 통제모형에서 성향이 추정 오차 범위(±1.96×표준오차) 밖인 평가자 · 기준 맞추기 교육이나 평가 근거 공동 검토 대상으로 검토하세요")]
    : [h("b", {}, "뚜렷한 성향의 평가자 없음 · "), "기본 통제모형에서 모든 평가자의 성향이 추정 오차 범위 안에 있습니다"]);
  const pos = (x) => 50 + (x / max) * 50;
  $("rater-body").replaceChildren(...[...m.raters].sort((a, b) => a.effect - b.effect).map((r) => {
    const w = (Math.abs(r.effect) / max) * 50, ci = 1.96 * (r.effect_se || 0);
    const open = () => { S.f = { ...S.f, rater: r.rater_id, dept: "" }; go("review"); };
    return h("tr", { tabindex: "0", onclick: open, onkeydown: activate(open) },
      h("th", { scope: "row", class: "c-person" }, h("div", { class: "person" }, avatar(r.rater_id, r.rater_name || r.rater_id, "sm"), h("span", {}, r.rater_name || r.rater_id, " ", h("span", { class: "person-sub" }, r.rater_id)))),
      h("td", { class: "num", "data-label": "평가 인원" }, r.n),
      h("td", { class: "c-bar" }, h("div", { class: "lean", "aria-hidden": "true" }, h("span", { class: r.effect >= 0 ? "up" : "down", style: r.effect >= 0 ? `left:50%;width:${w}%` : `left:${50 - w}%;width:${w}%` }),
        ci ? h("i", { class: "ci", style: `left:${pos(r.effect - ci)}%;width:${pos(r.effect + ci) - pos(r.effect - ci)}%` }) : null)),
      h("td", { class: "num", "data-label": "성향" }, h("span", { class: leanCls(r.effect) }, `${lean(r.effect)} ${signed(r.effect, 3)}`), ci ? h("span", { class: "person-sub" }, ` ±${ci.toFixed(2)}`) : null),
      h("td", { "data-label": "확실성" }, r.clear ? h("span", { class: `pill ${r.effect > 0 ? "blue" : "orange"}` }, "뚜렷함") : h("span", { class: "muted" }, "오차 범위 안")),
      h("td", { class: "num", "data-label": "원평균 → 보정" }, f2(r.raw_mean), h("span", { class: "arrow" }, "→"), f2(r.adjusted_mean)),
      h("td", { class: "num", "data-label": "명단 변동" }, moves[r.rater_id] ? h("span", { class: "pill" }, `${moves[r.rater_id]}명`) : "–"));
  }));
}

/* ---------- 최종 ---------- */
function renderFinal() {
  const L = lists(), m = model();
  const bar = $("final-bar");
  bar.classList.toggle("ready", !L.open);
  fill(bar,
    h("span", { class: "fb-num" }, `${L.finalRows.length}명`),
    h("span", { class: "fb-text" }, L.open ? `확정 전 · 미결정 ${L.open}명은 명단에서 빠져 있습니다` : `검토 완료 · 면담 가능 ${S.k}명 기준`),
    L.noReason.length ? h("span", { class: "pill red" }, `사유 미입력 ${L.noReason.length}`) : null,
    !L.open && L.finalRows.length !== S.k ? h("span", { class: "pill red" }, `면담 가능 인원보다 ${Math.abs(L.finalRows.length - S.k)}명 ${L.finalRows.length > S.k ? "많음" : "적음"}`) : null,
    h("span", { class: "spacer" }),
    L.open ? h("button", { type: "button", class: "btn", onclick: () => { S.f = { ...S.f, state: "open" }; go("review"); } }, "미결정 검토하기", icon("arrow")) : null,
    S.signed ? h("span", { class: "pill blue" }, icon("check"), `확정 ${fmtTime(S.signed)}`) : null,
    S.signed ? h("button", { type: "button", class: "btn", "data-fid": "unsign", onclick: () => { logEvent("명단 확정 해제", "", "", ""); S.signed = null; keepFocus(render, () => $("sign")); } }, "확정 해제")
      : !L.open ? h("button", { type: "button", class: "btn primary", id: "sign", "data-fid": "sign", disabled: !!L.noReason.length || L.finalRows.length !== S.k,
        title: L.noReason.length ? "사유를 모두 입력해야 확정할 수 있습니다" : L.finalRows.length !== S.k ? "최종 명단 인원을 면담 가능 인원과 맞춰야 확정할 수 있습니다" : "",
        onclick: () => { S.signed = new Date(); logEvent("명단 확정", "", "", `${L.finalRows.length}명`); keepFocus(render, () => $("final-bar").querySelector("[data-fid=unsign]")); toast("최종 명단을 확정했습니다 · 조건과 결정이 잠깁니다"); } }, icon("check"), "명단 확정") : null);
  renderHistory();
  $("final-note").textContent = `${MODEL_LABEL[m.model]} · 보정 순위순`;
  const plan = opsPlan(L.finalRows);
  $("ops-hrbp").value = S.ops.hrbp; $("ops-weeks").value = S.ops.weeks;
  fill($("ops-stats"),
    h("div", {}, h("dt", {}, "HRBP 1인 주당"), h("dd", { class: plan.per > 13 ? "warn" : "" }, `${plan.per}건`)),
    h("div", {}, h("dt", {}, "HRBP 1인 전체"), h("dd", {}, `${Math.ceil(L.finalRows.length / plan.hrbp)}건`)),
    h("div", {}, h("dt", {}, "판단"), h("dd", { class: plan.per > 13 ? "warn" : "ok" }, plan.per > 13 ? "주 13건 초과 · 기간·인원 조정 필요" : "운영 가능 범위")));
  const whyPill = { "공통": "", "보정 반영": "blue", "원점수 유지": "orange" };
  $("final-body").replaceChildren(...(L.finalRows.length ? L.finalRows.map(({ e, why }, i) => h("tr", {},
    h("td", { class: "num muted c-no" }, i + 1),
    h("td", { class: "c-person" }, person(e)),
    h("td", { class: "c-rater", "data-label": "평가자" }, raterCell(e.rater_id)),
    h("td", { class: "num c-raw", "data-label": "원점수" }, `${f2(e.rating_score)} · ${e.raw_rank}위`),
    h("td", { class: "num c-adj", "data-label": "보정점수" }, `${f2(e[`adj_${m.model}`])} · ${e[L.key]}위`),
    h("td", { class: "c-why" }, h("span", { class: `pill ${whyPill[why]}` }, why)),
    h("td", { class: "num c-week", "data-label": "주차" }, `${plan.at(i).week}주차`),
    h("td", { class: "c-who", "data-label": "담당" }, plan.at(i).who),
    h("td", { class: `c-reason${dec(e.employee_id).reason ? "" : " muted"}`, "data-label": "사유" }, dec(e.employee_id).reason || "–"))) : [h("tr", { class: "empty-row" }, h("td", { colspan: 9 }, "명단이 비어 있습니다"))]));
}

/* ---------- 근거 ---------- */
// 보정 손익 조건 (이론 근사): C < τ·√(τ²+2W/n). C는 평가자 평균에 섞인 성과 차이의 분산.
function renderTradeoff() {
  const box = $("tradeoff"), td = S.data && S.data.tradeoff;
  if (!td) { box.replaceChildren(h("p", { class: "muted" }, "기본 통제모형을 산출하지 못해 계산할 수 없습니다")); return; }
  const gain = (c) => { const lam = (td.tau2 + c) / (td.tau2 + c + td.w / td.n); return td.tau2 - ((1 - lam) ** 2 * td.tau2 + lam ** 2 * c); };
  const out = h("p", { class: "agree", id: "trade-out", role: "status" });
  const slider = h("input", { type: "range", id: "trade-sd", min: "0", max: "0.6", step: "0.01", value: "0.1", "aria-label": "평가자 평균에 섞인 성과 차이의 표준편차(점)" });
  const update = () => {
    const s = Number(slider.value), g = gain(s * s);
    out.className = `agree${g > 0 ? "" : " mixed"}`;
    out.textContent = `성과 차이 SD ${s.toFixed(2)}점 가정 · 평균제곱오차가 ${g > 0 ? "줄어 보정 이득" : "늘어 보정 손실"} (평가자 분산 대비 ${(g / td.tau2 * 100).toFixed(0)}%)`;
  };
  slider.addEventListener("input", update); update();
  box.replaceChildren(
    h("p", {}, `이 자료의 평가자 SD는 ${f3(Math.sqrt(td.tau2))}점, 평가자당 ${td.n.toFixed(0)}명입니다. 평가자가 맡은 직원들의 실제 성과 평균이 서로 `, h("b", {}, `약 ${td.c_star_sd.toFixed(2)}점(SD) 이상`), " 다르면 보정이 이득보다 손실이 큰 것으로 계산됩니다."),
    h("label", { for: "trade-sd", class: "d-label" }, "평가자 평균에 섞였다고 가정하는 성과 차이의 SD(점)"), slider, out,
    h("p", { class: "muted" }, "평균제곱오차 근사입니다. 배정을 무작위로 했다면 이 값은 0에 가깝고, 모르면 위 모의실험 표와 배정 진단을 따르세요. 모의실험 25칸 중 판정이 분명한 23칸에서 21칸의 방향이 맞았고 핵심 조건 근처에서 어긋났습니다."));
}
async function renderEvidence() {
  renderTradeoff();
  const body = $("evidence-body"), lead = $("evidence-lead");
  if (!S.evidence) {
    body.replaceChildren(h("tr", { class: "empty-row" }, h("td", { colspan: 8 }, "불러오는 중")));
    if (!(await ensureEvidence())) {
      body.replaceChildren(h("tr", { class: "empty-row" }, h("td", { colspan: 8 }, `분석 근거를 불러오지 못했습니다 · ${S.evidenceError}`)));
      lead.replaceChildren();
      setStatus("분석 근거 불러오기 실패 · 메뉴를 다시 누르면 재시도합니다", "error");
      return;
    }
  }
  $("ev-n").value = String(S.evN);
  const rows = S.evidence.rows.filter((r) => r.n === S.evN && r.cutoff_pct === 20);
  const pick = (sd, a) => rows.find((r) => r.rater_sd_true === sd && r.assignment === a && r.model === "baseline");
  lead.replaceChildren(...[[0.15, "random", "SD 0.15 · 무작위 배정"], [0.15, "partial_nonrandom", "SD 0.15 · 부분 비무작위"], [0.35, "partial_nonrandom", "SD 0.35 · 부분 비무작위"]].map(([sd, a, label]) => {
    const r = pick(sd, a);
    return h("dl", {}, h("dt", {}, label), h("dd", {}, r ? pp(r.delta_mean) : "–"),
      h("div", { class: "f-sub" }, r ? `선정오류 ${(r.raw_error_mean * 100).toFixed(1)}% → ${(r.adjusted_error_mean * 100).toFixed(1)}% · ${r.classification}` : ""));
  }));
  const order = { unadjusted: 0, baseline: 1, goal_difficulty: 2 };
  rows.sort((a, b) => a.rater_sd_true - b.rater_sd_true || a.assignment.localeCompare(b.assignment) || order[a.model] - order[b.model]);
  const tag = { "개선": "green", "악화": "red", "차이 미미": "" };
  body.replaceChildren(...rows.map((r) => h("tr", {},
    h("td", { class: "num" }, r.rater_sd_true.toFixed(2)),
    h("td", {}, r.assignment === "random" ? "무작위" : "부분 비무작위"),
    h("td", {}, MODEL_LABEL[r.model]),
    h("td", { class: "num" }, `${(r.raw_error_mean * 100).toFixed(1)}%`), h("td", { class: "num" }, `${(r.adjusted_error_mean * 100).toFixed(1)}%`),
    h("td", { class: "num" }, pp(r.delta_mean)),
    h("td", { class: "num muted" }, `[${signed(r.mc_low_95 * 100, 2)}, ${signed(r.mc_high_95 * 100, 2)}]`),
    h("td", {}, h("span", { class: `pill ${tag[r.classification] || ""}` }, r.classification)))));
}

/* ---------- 내보내기 ---------- */
const esc = (v) => {
  const str = String(v ?? "");
  const formula = /^[=+\-@]/.test(str); // 엑셀 수식 주입 방지
  return /[",\r\n]/.test(str) || formula ? `"${formula ? "'" : ""}${str.replace(/"/g, '""')}"` : str;
};
function download(name, head, rows) {
  const blob = new Blob(["﻿" + [head, ...rows].map((r) => r.map(esc).join(",")).join("\r\n")], { type: "text/csv;charset=utf-8" });
  const a = h("a", { href: URL.createObjectURL(blob), download: name });
  document.body.append(a); a.click(); a.remove();
  S.dirty = false; renderShell();
}
const stamp = () => new Date().toISOString().slice(0, 10);
function exportFinal() {
  const L = lists(), m = model();
  const plan = opsPlan(L.finalRows);
  download(`최종면담명단_${stamp()}.csv`,
    ["No", "사번", "이름", "부서", "직급", "평가자", "원점수", "원순위", "보정점수", "보정순위", "포함근거", "사유", "면담주차", "담당", "보정방식", "면담가능인원", "확정시각"],
    L.finalRows.map(({ e, why }, i) => [i + 1, e.employee_id, e.employee_name || "", e.department, e.job_level, raterName(e.rater_id), e.rating_score, e.raw_rank, e[`adj_${m.model}`], e[L.key], why, dec(e.employee_id).reason, plan.at(i).week, plan.at(i).who, MODEL_LABEL[m.model], S.k, S.signed ? fmtTime(S.signed) : "미확정"]));
  toast(`최종 명단 ${L.finalRows.length}명을 내보냈습니다`);
}
function exportLog() {
  const L = lists(), m = model();
  const label = { in: "보정 후 새로 포함", out: "보정 후 제외" };
  download(`보정검토기록_${stamp()}.csv`,
    ["사번", "이름", "부서", "직급", "평가자", "평가자성향", "원점수", "원순위", "보정점수", "보정순위", "구분", "모형일치", "면담", "사유", "점수수정전", "보정방식", "면담가능인원"],
    [...L.both.map((e) => ({ t: "both", e })), ...L.changed].map(({ t, e }) => [
      e.employee_id, e.employee_name || "", e.department, e.job_level, raterName(e.rater_id), raterOf(e.rater_id).effect.toFixed(4),
      e.rating_score, e.raw_rank, e[`adj_${m.model}`], e[L.key],
      t === "both" ? "공통" : label[t], agreeText(agreement(e, t === "both" ? "in" : t)), t === "both" ? "포함" : choice(dec(e.employee_id).include), dec(e.employee_id).reason, S.edits.has(e.employee_id) ? S.edits.get(e.employee_id) : "", MODEL_LABEL[m.model], S.k]));
  toast(`검토 기록 ${L.both.length + L.changed.length}행을 내보냈습니다`);
}

/* ---------- 이벤트 ---------- */
window.addEventListener("hashchange", route);
document.addEventListener("click", (e) => {
  const a = e.target.closest?.('a[href^="#"]');
  if (a && a.getAttribute("href") === location.hash) route();
});
function setLnb(open) {
  $("app").classList.toggle("lnb-open", open);
  $("scrim").hidden = !open;
  $("lnb-toggle").setAttribute("aria-expanded", String(open));
}
function closeSheet() {
  S.sheet = false;
  renderReview();
  document.querySelector(`[data-fid="row:${CSS.escape(S.sel || "")}"]`)?.focus();
}
// 768px 이하에서는 메뉴가 닫힌 채 시작
if (MOBILE.matches) $("lnb-toggle").setAttribute("aria-expanded", "false");
$("scrim").addEventListener("click", () => setLnb(false));
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if ($("app").classList.contains("lnb-open")) { setLnb(false); $("lnb-toggle").focus(); }
  else if (S.sheet) closeSheet();
});
$("more-filters").addEventListener("click", () => {
  const on = $("cond").classList.toggle("show");
  $("more-filters").setAttribute("aria-expanded", String(on));
});
let resizeTimer;
window.addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    if (!SHEET.matches) S.sheet = false;
    if (S.data && (S.view === "summary" || S.view === "review")) render();
  }, 150);
});
// 행·점은 Enter와 Space 모두로 실행
const activate = (fn) => (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); fn(); } };
window.addEventListener("beforeunload", (e) => { if (S.dirty) { e.preventDefault(); e.returnValue = ""; } });
$("lnb-toggle").addEventListener("click", () => {
  if (MOBILE.matches) { setLnb(!$("app").classList.contains("lnb-open")); return; }
  const on = !$("app").classList.toggle("lnb-off");
  $("lnb-toggle").setAttribute("aria-expanded", String(on));
});
$("s-q").addEventListener("input", (e) => { S.sq = e.target.value; renderScores(); });
$("s-reset").addEventListener("click", resetScores);
$("h-export").addEventListener("click", exportHistory);
$("save-work").addEventListener("click", saveWork);
for (const [id, key, hi] of [["ops-hrbp", "hrbp", 20], ["ops-weeks", "weeks", 26]]) $(id).addEventListener("change", (e) => {
  const v = Math.round(Number(e.target.value));
  if (!(v >= 1 && v <= hi)) { e.target.value = S.ops[key]; setStatus(`1~${hi} 사이로 입력하세요`, "error"); return; }
  setStatus(""); S.ops[key] = v; renderFinal();
});
$("btn-demo").addEventListener("click", () => { if (!S.loading) load(api("/api/demo"), "데모 · 한빛제조 (가상)"); });
// 작업 파일: 새로고침·다른 날 이어하기용. 서버에 저장하지 않고 사용자가 파일로 보관한다.
const WORK_FORMAT = "rater-calibration-lens/work-v1";
function saveWork() {
  if (!S.data) return;
  const rows = S.data.employees.map((e) => Object.fromEntries(INPUT_COLS.filter((c) => c in e).map((c) => [c, e[c]])));
  const work = { format: WORK_FORMAT, savedAt: new Date().toISOString(), source: S.source, k: S.k, model: S.model, ops: S.ops,
    signed: S.signed && S.signed.toISOString(), edits: [...S.edits], decisions: [...S.decisions],
    log: S.log.map((r) => ({ ...r, at: r.at.toISOString() })), rows };
  const a = h("a", { href: URL.createObjectURL(new Blob([JSON.stringify(work)], { type: "application/json" })), download: `보정작업_${stamp()}.json` });
  document.body.append(a); a.click(); a.remove();
  S.dirty = false; renderShell();
  toast("작업 파일을 저장했습니다 · 직원 점수가 들어 있으니 사내 보안 폴더에 보관하세요");
}
async function restoreWork(file) {
  let w;
  try { w = JSON.parse(await file.text()); } catch { setStatus("작업 파일을 읽지 못했습니다 · 이 도구에서 저장한 .json 파일인지 확인하세요", "error"); return; }
  if (w?.format !== WORK_FORMAT || !Array.isArray(w.rows)) { setStatus("이 도구의 작업 파일이 아닙니다", "error"); return; }
  const ok = await load(api("/api/analyze/rows", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ rows: w.rows }) }), w.source || "작업 파일");
  if (!ok) return;
  S.k = Math.min(S.data.profile.n, Math.max(1, Number(w.k) || S.k));
  if (S.data.models.some((m) => m.model === w.model && m.status !== "failed")) S.model = w.model;
  S.ops = { ...S.ops, ...w.ops };
  S.edits = new Map(w.edits || []); S.decisions = new Map(w.decisions || []);
  S.log = (w.log || []).map((r) => ({ ...r, at: new Date(r.at) }));
  S.signed = w.signed ? new Date(w.signed) : null;
  S.dirty = false;
  render();
  toast(`${new Date(w.savedAt).toLocaleString("ko-KR")}에 저장한 작업을 이어갑니다 · 결정 ${S.decisions.size}건`);
}
const upload = (f) => {
  if (!f) return;
  if (/\.json$/i.test(f.name)) { restoreWork(f); return; }
  const fd = new FormData(); fd.append("file", f);
  load(api("/api/analyze", { method: "POST", body: fd }), f.name);
};
$("file").addEventListener("change", (e) => { upload(e.target.files[0]); e.target.value = ""; });
const drop = $("drop");
drop.addEventListener("click", () => $("file").click());
drop.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("file").click(); } });
drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
drop.addEventListener("dragleave", () => drop.classList.remove("over"));
drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); upload(e.dataTransfer.files[0]); });

$("model").addEventListener("change", (e) => { S.model = e.target.value; render(); toast(`보정 방식: ${MODEL_LABEL[S.model]}`); });
$("cap").addEventListener("change", (e) => {
  const v = Math.round(Number(e.target.value));
  if (!(v >= 1 && v <= S.data.profile.n)) { e.target.value = S.k; setStatus(`면담 가능 인원은 1~${S.data.profile.n}명 사이로 입력하세요`, "error"); return; }
  setStatus(""); S.k = v; render();
});
for (const [id, key] of [["f-kind", "kind"], ["f-dept", "dept"], ["f-rater", "rater"], ["f-state", "state"]]) $(id).addEventListener("change", (e) => { S.f[key] = e.target.value; render(); });
$("f-q").addEventListener("input", (e) => { S.f.q = e.target.value.trim(); keepFocus(renderReview); });
$("f-reset").addEventListener("click", () => { S.f = { kind: "", dept: "", rater: "", state: "", q: "" }; render(); });
$("ck-all").addEventListener("change", (e) => {
  const rows = filtered(lists());
  S.checked = new Set(e.target.checked ? rows.map(({ e: x }) => x.employee_id) : []);
  keepFocus(renderReview);
});
const bulk = (val) => {
  if (locked()) return;
  const n = S.checked.size;
  for (const id of S.checked) { logEvent("면담 결정(일괄)", id, choice(dec(id).include), choice(val)); S.decisions.set(id, { ...dec(id), include: val }); }
  S.dirty = true; S.checked.clear(); render();
  $("ck-all").focus();
  toast(`${n}명 ${val ? "포함" : "제외"} 처리 · 사유를 입력하세요`);
};
$("bulk-inc").addEventListener("click", () => bulk(true));
$("bulk-exc").addEventListener("click", () => bulk(false));
$("assign").addEventListener("change", (e) => { S.assign = e.target.value; renderVerdict(); });
$("ev-n").addEventListener("change", (e) => { S.evN = Number(e.target.value); renderEvidence(); });
// 검토 목록: ↑/↓ 로 행 이동
$("review-body").addEventListener("keydown", (e) => {
  if (!["ArrowDown", "ArrowUp"].includes(e.key) || e.target.tagName === "INPUT") return;
  const rows = filtered(lists()); const i = rows.findIndex(({ e: x }) => x.employee_id === S.sel);
  const nx = rows[i + (e.key === "ArrowDown" ? 1 : -1)];
  if (!nx) return;
  e.preventDefault(); S.sel = nx.e.employee_id; renderReview();
  document.querySelector(`[data-fid="row:${CSS.escape(S.sel)}"]`)?.focus();
});

if (STATIC) window.RCLPy.boot((msg) => { if (!S.data) setStatus(msg); }).catch((e) => setStatus(e.message, "error")); // 첫 화면부터 미리 준비
route();
