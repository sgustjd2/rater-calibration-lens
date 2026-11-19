// 상태는 브라우저 메모리에만 둔다. 업로드 값은 textContent로만 그린다 (XSS 방지).
const $ = (id) => document.getElementById(id);
const S = { data: null, model: "baseline", k: 0, decisions: new Map(), evidence: null, evN: 500 };
const PRESETS = [0.1, 0.2, 0.3];  // 면담 가능 인원 = 대상 × 비율 (기본 20%)
const DECISION = { "": "미결정", keep: "원점수 명단 유지", adjust: "보정 반영" };
const f2 = (x) => (x == null ? "–" : x.toFixed(2));
const f3 = (x) => (x == null ? "–" : x.toFixed(3));
const pct = (x) => (x == null ? "–" : (x * 100).toFixed(1) + "%");
const signed = (x, d = 3) => (x > 0 ? "+" : x < 0 ? "−" : "") + Math.abs(x).toFixed(d);

function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat()) if (c != null) el.append(c instanceof Node ? c : String(c));
  return el;
}

function setStatus(msg, kind = "", list = []) {
  const s = $("status");
  s.className = "status " + kind;
  s.replaceChildren(msg ? msg : "", ...(list.length ? [h("ul", {}, list.map((e) => h("li", {}, e)))] : []));
}

async function load(promise, label) {
  setStatus(`${label} 분석 중… 평가자 효과 모형 3개를 적합합니다.`);
  try {
    const r = await promise;
    const body = await r.json().catch(() => ({}));
    if (!r.ok) {
      const errs = body.errors || [body.detail || `요청 실패 (${r.status})`];
      setStatus("파일을 분석할 수 없습니다. 아래 내용을 고친 뒤 다시 올려 주세요.", "error", errs);
      return;
    }
    S.data = body;
    S.decisions.clear();
    S.k = Math.max(1, Math.round(body.profile.n * 0.2));
    if (!body.models.some((m) => m.model === S.model && m.status !== "failed")) S.model = body.models.find((m) => m.status !== "failed")?.model;
    setStatus("");
    $("source").textContent = `${label} · ${body.profile.n.toLocaleString()}명 · 평가자 ${body.profile.raters}명`;
    $("empty").hidden = true;
    $("result").hidden = false;
    render();
  } catch (e) {
    setStatus("서버에 연결하지 못했습니다. 앱이 실행 중인지 확인해 주세요.", "error");
  }
}

function segmented(container, options, value, onPick) {
  container.replaceChildren(...options.map((o) => h("button", {
    type: "button", role: "radio", "aria-checked": String(o.value === value), disabled: o.disabled,
    tabindex: o.value === value ? "0" : "-1", onclick: () => onPick(o.value),
    onkeydown: (e) => {
      if (!["ArrowRight", "ArrowLeft"].includes(e.key)) return;
      const btns = [...container.querySelectorAll("button:not(:disabled)")];
      const i = btns.indexOf(e.target) + (e.key === "ArrowRight" ? 1 : -1);
      const next = btns[(i + btns.length) % btns.length];
      next.focus(); next.click();
    },
  }, o.label)));
}

function currentModel() { return S.data.models.find((m) => m.model === S.model); }

function lists() {
  const m = currentModel(), k = S.k, key = `rank_${m.model}`;
  const emp = S.data.employees;
  const inRaw = (e) => e.raw_rank <= k, inAdj = (e) => e[key] <= k;
  return {
    k, key,
    entered: emp.filter((e) => inAdj(e) && !inRaw(e)).sort((a, b) => a[key] - b[key]),
    left: emp.filter((e) => inRaw(e) && !inAdj(e)).sort((a, b) => a.raw_rank - b.raw_rank),
    both: emp.filter((e) => inRaw(e) && inAdj(e)),
  };
}

function render() {
  const d = S.data;
  segmented($("seg-model"), d.models.map((m) => ({ value: m.model, label: m.status === "failed" ? `${m.label} (산출 불가)` : m.label, disabled: m.status === "failed" })), S.model, (v) => { S.model = v; render(); });
  const n = d.profile.n;
  segmented($("seg-cut"), PRESETS.map((p) => ({ value: Math.round(n * p), label: `${Math.round(p * 100)}% · ${Math.round(n * p)}명` })), S.k, (v) => { S.k = v; render(); });
  Object.assign($("cap"), { max: n, value: S.k });
  $("warnings").replaceChildren(...d.warnings.map((w) => h("li", {}, w)),
    ...d.models.filter((m) => m.status === "failed").map((m) => h("li", {}, `${m.label} 모형이 수렴하지 않아 제외했습니다.`)));

  const m = currentModel(), L = lists(), turnover = 1 - L.both.length / S.k;
  $("k-changed").textContent = L.entered.length;
  $("k-of").textContent = `/ ${S.k}명`;
  $("k-turn").textContent = `면담 ${S.k}명(하위 ${(S.k / n * 100).toFixed(0)}%) 기준 교체율 ${pct(turnover)} · ${m.label}`;
  $("k-sd").textContent = `${f3(m.rater_sd)} · ${f3(m.icc)}`;
  $("k-rho").textContent = f3(m.cutoffs["20"].spearman);  // 순위 상관은 인원과 무관
  $("k-n").textContent = `${d.profile.n.toLocaleString()}명`;
  $("k-n-sub").textContent = `평가자 ${d.profile.raters}명 · 평가자당 ${d.profile.min_per_rater}~${d.profile.max_per_rater}명`;

  const b = $("boundary");
  b.hidden = m.status !== "boundary_zero";
  b.textContent = "이 모형에서는 평가자 효과가 0으로 추정되어 보정 명단이 원점수 명단과 같습니다.";

  renderReview(L);
  renderRaters(m);
}

function renderReview(L) {
  const onlyOpen = $("only-open").checked;
  const rows = [...L.entered.map((e) => ["in", e]), ...L.left.map((e) => ["out", e])];
  const eff = Object.fromEntries(currentModel().raters.map((r) => [r.rater_id, r.effect]));
  const decided = rows.filter(([, e]) => S.decisions.get(e.employee_id)?.decision).length;
  const final = L.both.length + rows.filter(([t, e]) => {
    const dec = S.decisions.get(e.employee_id)?.decision;
    return (t === "in" && dec === "adjust") || (t === "out" && dec === "keep");
  }).length;
  $("progress").textContent = `바뀐 ${rows.length}명 중 ${decided}명 결정 · 공통 ${L.both.length}명 · 현재 최종 명단 ${final}명 (미결정자 제외)`;

  const body = $("review-body");
  const visible = rows.filter(([, e]) => !onlyOpen || !S.decisions.get(e.employee_id)?.decision);
  if (!visible.length) {
    body.replaceChildren(h("tr", { class: "empty-row" }, h("td", { colspan: 10 }, rows.length ? "모든 변경 대상을 결정했습니다." : "보정 전후 명단이 같습니다.")));
    return;
  }
  body.replaceChildren(...visible.map(([t, e]) => {
    const st = S.decisions.get(e.employee_id) || { decision: "", reason: "" };
    const ef = eff[e.rater_id];
    const save = (patch) => { S.decisions.set(e.employee_id, { ...st, ...patch }); Object.assign(st, patch); };
    return h("tr", { class: st.decision ? "decided" : "" },
      h("td", {}, h("span", { class: `tag ${t}` }, t === "in" ? "들어옴" : "빠짐")),
      h("td", {}, e.employee_id),
      h("td", {}, `${e.department} · ${e.job_level}`),
      h("td", {}, h("span", { class: ef > 0 ? "pos" : ef < 0 ? "neg" : "" }, `${e.rater_id} ${signed(ef)}`)),
      h("td", { class: "num" }, f2(e.rating_score)),
      h("td", { class: "num" }, e.raw_rank),
      h("td", { class: "num" }, f2(e[`adj_${S.model}`])),
      h("td", { class: "num" }, e[L.key]),
      h("td", {}, h("select", { "aria-label": `${e.employee_id} 결정`, onchange: (ev) => { save({ decision: ev.target.value }); renderReview(lists()); } },
        Object.entries(DECISION).map(([v, label]) => { const o = h("option", { value: v }, label); o.selected = v === st.decision; return o; }))),
      h("td", {}, h("input", { type: "text", value: st.reason, placeholder: "예: 평가자 엄격 성향 확인, 팀장 면담 결과", "aria-label": `${e.employee_id} 사유`, oninput: (ev) => save({ reason: ev.target.value }) })),
    );
  }));
}

function renderRaters(m) {
  const max = Math.max(...m.raters.map((r) => Math.abs(r.effect)), 1e-9);
  const rows = [...m.raters].sort((a, b) => a.effect - b.effect);
  $("rater-body").replaceChildren(...rows.map((r) => {
    const w = (Math.abs(r.effect) / max) * 50;
    const bar = h("span", { class: r.effect >= 0 ? "pos" : "neg", style: r.effect >= 0 ? `left:50%;width:${w}%` : `left:${50 - w}%;width:${w}%` });
    return h("tr", {},
      h("th", { scope: "row" }, r.rater_id),
      h("td", { class: "num" }, r.n), h("td", { class: "num" }, f2(r.raw_mean)),
      h("td", { class: "num" }, h("span", { class: r.effect > 0 ? "pos" : r.effect < 0 ? "neg" : "" }, signed(r.effect))),
      h("td", {}, h("div", { class: "dbar", "aria-hidden": "true" }, bar)),
      h("td", { class: "num" }, f2(r.adjusted_mean)));
  }));
}

async function renderEvidence() {
  if (!S.evidence) S.evidence = await (await fetch("/api/evidence")).json();
  const ev = S.evidence;
  $("evidence-intro").textContent = `기말 분석의 가상자료 시뮬레이션(조건별 ${ev.rows[0]?.requested_reps ?? 1000}회 반복, 평가자 ${ev.generator.raters}명) 결과입니다. 하위 20% 기준, Δ가 음수면 보정 명단의 선정오류가 더 낮았다는 뜻입니다.`;
  segmented($("seg-ev-n"), [500, 1000].map((n) => ({ value: n, label: `N = ${n}` })), S.evN, (v) => { S.evN = v; renderEvidence(); });
  const order = { unadjusted: 0, baseline: 1, goal_difficulty: 2 };
  const rows = ev.rows.filter((r) => r.n === S.evN && r.cutoff_pct === 20)
    .sort((a, b) => a.rater_sd_true - b.rater_sd_true || a.assignment.localeCompare(b.assignment) || order[a.model] - order[b.model]);
  const tag = { "개선": "ok", "악화": "bad" };
  $("evidence-body").replaceChildren(...rows.map((r) => h("tr", {},
    h("td", { class: "num" }, r.rater_sd_true.toFixed(2)),
    h("td", {}, r.assignment === "random" ? "무작위" : "부분 비무작위"),
    h("td", {}, r.model_label),
    h("td", { class: "num" }, pct(r.raw_error_mean)), h("td", { class: "num" }, pct(r.adjusted_error_mean)),
    h("td", { class: "num" }, `${signed(r.delta_mean * 100, 2)}%p`),
    h("td", { class: "num" }, `[${signed(r.mc_low_95 * 100, 2)}, ${signed(r.mc_high_95 * 100, 2)}]`),
    h("td", {}, h("span", { class: `tag ${tag[r.classification] || "na"}` }, r.classification)))));
}

function exportCsv() {
  const m = currentModel(), L = lists();
  const label = (t) => ({ both: "공통", in: "보정 후 들어옴", out: "보정 후 빠짐" }[t]);
  const rows = [...L.both.map((e) => ["both", e]), ...L.entered.map((e) => ["in", e]), ...L.left.map((e) => ["out", e])];
  const head = ["employee_id", "rater_id", "department", "job_level", "rating_score", "adjusted_score", "raw_rank", "adjusted_rank", "구분", "결정", "사유", "모형", "기준"];
  const esc = (v) => { const s = String(v ?? ""); return /[",\n]|^[=+\-@]/.test(s) ? `"${(/^[=+\-@]/.test(s) ? "'" : "") + s.replace(/"/g, '""')}"` : s; };
  const lines = rows.map(([t, e]) => {
    const st = S.decisions.get(e.employee_id) || {};
    const dec = t === "both" ? "공통(검토 불필요)" : DECISION[st.decision || ""];
    return [e.employee_id, e.rater_id, e.department, e.job_level, e.rating_score, e[`adj_${m.model}`], e.raw_rank, e[L.key], label(t), dec, st.reason || "", m.label, `면담 ${S.k}명`].map(esc).join(",");
  });
  const blob = new Blob(["﻿" + [head.join(","), ...lines].join("\r\n")], { type: "text/csv;charset=utf-8" });
  const a = h("a", { href: URL.createObjectURL(blob), download: `면담명단_검토_${m.model}_${S.k}명.csv` });
  document.body.append(a); a.click(); a.remove();
  setStatus(`검토 결과 ${rows.length}행을 CSV로 내보냈습니다.`);
}

// 탭: 화살표 키 이동
const tabs = ["review", "raters", "evidence"];
function selectTab(name) {
  for (const t of tabs) {
    const on = t === name;
    $(`tab-${t}`).setAttribute("aria-selected", String(on));
    $(`tab-${t}`).tabIndex = on ? 0 : -1;
    $(`panel-${t}`).hidden = !on;
  }
  if (name === "evidence") renderEvidence();
}
for (const t of tabs) {
  $(`tab-${t}`).addEventListener("click", () => selectTab(t));
  $(`tab-${t}`).addEventListener("keydown", (e) => {
    if (!["ArrowRight", "ArrowLeft"].includes(e.key)) return;
    const next = tabs[(tabs.indexOf(t) + (e.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length];
    selectTab(next); $(`tab-${next}`).focus();
  });
}

const startDemo = () => load(fetch("/api/demo"), "데모 데이터");
$("btn-demo").addEventListener("click", startDemo);
document.querySelector("[data-demo]").addEventListener("click", startDemo);
$("file").addEventListener("change", (e) => {
  const f = e.target.files[0];
  if (!f) return;
  const fd = new FormData(); fd.append("file", f);
  load(fetch("/api/analyze", { method: "POST", body: fd }), f.name);
  e.target.value = "";
});
$("cap").addEventListener("change", (e) => {
  const v = Math.round(Number(e.target.value));
  if (!S.data || !(v >= 1 && v <= S.data.profile.n)) { e.target.value = S.k; return; }
  S.k = v; render();
});
$("only-open").addEventListener("change", () => renderReview(lists()));
$("btn-export").addEventListener("click", exportCsv);
