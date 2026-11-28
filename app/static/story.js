// 18초 모션 스토리: 점수의 줄 → 평가자의 선 → 맞춘 선 → 확정.
// 화면 상태는 시각 t의 함수다. 모든 요소가 같은 18초 타임라인(WAAPI)을 쓰므로 재생·정지·장면 이동이 currentTime 하나로 된다.
// 수치는 가상 조직 500명 데모의 분석 결과(평가자 성향, 새로 포함 20·제외 20). 라이브러리·영상 파일 없음.
(() => {
  const root = document.getElementById("story");
  if (!root || !root.animate) return; // 지원하지 않으면 글 설명만 보인다
  const svg = root.querySelector("svg");
  const NS = "http://www.w3.org/2000/svg";
  const T = 18000;
  const SCENES = [
    { at: 0, still: 3990, title: "점수로 줄을 세우면", sub: "낮은 점수 20%가 면담 대상이 돼요" },
    { at: 4200, still: 7900, title: "평가자마다 기준선이 달라요", sub: "같은 성과도 누구에게 받느냐에 따라 점수가 달라져요" },
    { at: 8400, still: 12100, title: "기준선을 맞추면", sub: "20명이 새로 들어오고 20명이 빠져요" },
    { at: 12600, still: 15420, title: "사람이 확인하고 확정해요", sub: "바뀐 사람마다 포함 여부와 사유를 남겨요" },
  ];
  const BLUE = "#4f82f0", AMBER = "#f0a020", GREY = "#8b9ab8", WHITE = "#ffffff", RED = "#ff7a6b";
  const anims = [];

  const el = (tag, attrs = {}, parent = svg, text) => {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    if (text != null) n.textContent = text;
    parent.appendChild(n);
    return n;
  };
  // frames: [[ms, 속성], ...] — 처음과 끝은 자동으로 채운다
  const track = (node, frames) => {
    const kf = frames.map(([t, p]) => ({ ...p, offset: t / T, easing: "cubic-bezier(.45, 0, .2, 1)" }));
    if (kf[0].offset > 0) kf.unshift({ ...kf[0], offset: 0 });
    if (kf[kf.length - 1].offset < 1) kf.push({ ...kf[kf.length - 1], offset: 1 });
    anims.push(node.animate(kf, { duration: T, iterations: Infinity, fill: "both" }));
    return node;
  };
  const at = (x, y, s = 1) => `translate(${x}px, ${y}px) scale(${s})`;
  const pop = (node, t, out) => track(node, [[t, { opacity: 0, transform: "scale(.2)" }], [t + 420, { opacity: 1, transform: "scale(1.18)" }], [t + 620, { opacity: 1, transform: "scale(1)" }],
    ...(out ? [[out, { opacity: 1, transform: "scale(1)" }], [out + 350, { opacity: 0, transform: "scale(.6)" }]] : [])]);
  const rise = (node, t, out, dy = 28) => track(node, [[t, { opacity: 0, transform: `translateY(${dy}px)` }], [t + 500, { opacity: 1, transform: "translateY(0px)" }],
    ...(out ? [[out, { opacity: 1, transform: "translateY(0px)" }], [out + 350, { opacity: 0, transform: `translateY(${-dy}px)` }]] : [])]);
  const draw = (node, t, ms) => { node.setAttribute("pathLength", "1"); node.style.strokeDasharray = "1";
    return track(node, [[t - 1, { strokeDashoffset: 1, opacity: 0 }], [t, { strokeDashoffset: 1, opacity: 1 }], [t + ms, { strokeDashoffset: 0, opacity: 1 }]]); };
  let seed = 7; const rand = () => ((seed = (seed * 16807) % 2147483647) / 2147483647); // 매번 같은 흩어짐

  // 장면 1: 흩어진 점수가 낮은 순서로 줄을 선다
  const s1 = el("g");
  const N = 45, LOW = 9;
  for (let i = 0; i < N; i++) {
    const x = 90 + i * 17.7, y = 372 - i * 5.4;
    const sx = 60 + rand() * 840, sy = 40 + rand() * 380;
    const d = el("circle", { cx: 0, cy: 0, r: 8, fill: GREY }, s1);
    const t = (i % 15) * 45;
    track(d, [[t, { opacity: 0, transform: at(sx, sy, .2), fill: GREY }], [t + 500, { opacity: 1, transform: at(sx, sy, 1), fill: GREY }],
      [1300 + i * 12, { opacity: 1, transform: at(sx, sy, 1), fill: GREY }], [2400 + i * 12, { opacity: 1, transform: at(x, y, 1), fill: GREY }],
      [3000, { opacity: 1, transform: at(x, y, 1), fill: GREY }], [3300 + (i < LOW ? i * 40 : 0), { opacity: i < LOW ? 1 : .35, transform: at(x, y, i < LOW ? 1.35 : 1), fill: i < LOW ? AMBER : GREY }]]);
  }
  draw(el("path", { d: "M82 392 v16 h160 v-16", fill: "none", stroke: AMBER, "stroke-width": 3, "stroke-linecap": "round" }, s1), 3200, 500);
  rise(el("text", { x: 162, y: 446, class: "s-label", fill: AMBER, "text-anchor": "middle" }, s1, "하위 20%"), 3450);
  track(s1, [[4100, { opacity: 1, transform: at(0, 0) }], [4500, { opacity: 0, transform: at(-120, 0) }]]);

  // 장면 2~3: 평가자 세 명의 선이 그려지고, 같은 기준선으로 모인다
  const s2 = el("g");
  const wave = [0, -22, 8, -34, -6, -28, 12, -16, 4, -24];
  const pts = (base) => wave.map((w, i) => [110 + i * 82, base + w]);
  const RATERS = [
    { base: 130, color: BLUE, ink: "#6c9bff", name: "윤수진 · 후하게 +0.29", move: 124 },
    { base: 262, color: GREY, name: "평균 기준", move: 0 },
    { base: 394, color: AMBER, name: "김희태 · 박하게 −0.52", move: -124 },
  ];
  RATERS.forEach((r, i) => {
    const g = el("g", {}, s2);
    const p = pts(r.base);
    draw(el("path", { d: "M" + p.map((q) => q.join(" ")).join(" L"), fill: "none", stroke: r.color, "stroke-width": 7, "stroke-linecap": "round", "stroke-linejoin": "round" }, g), 4500 + i * 420, 1500);
    p.forEach(([x, y], j) => { if (j % 2 === 0) pop(el("circle", { cx: x, cy: y, r: 9, fill: "#14203a", stroke: WHITE, "stroke-width": 3.5, class: "s-fb" }, g), 4750 + i * 420 + j * 130); });
    rise(el("text", { x: 110, y: r.base - 52, class: "s-label", fill: r.ink || r.color }, g, r.name), 5200 + i * 420, 8500);
    const dx = (i - 1) * 7;
    track(g, [[8800, { transform: at(0, 0) }], [10200, { transform: at(0, r.move + dx) }]]);
  });
  draw(el("path", { d: "M70 276 H890", fill: "none", stroke: RED, "stroke-width": 4, "stroke-linecap": "round" }, s2), 10100, 900);
  rise(el("text", { x: 890, y: 320, class: "s-label", fill: RED, "text-anchor": "end" }, s2, "면담 경계"), 10600);
  [["새로 포함 20", "#2b62d9", 200], ["제외 20", AMBER, 510]].forEach(([label, color, x], i) => {
    const g = el("g", {}, s2);
    el("rect", { x, y: 62, width: 250, height: 72, rx: 18, fill: color }, g);
    el("text", { x: x + 125, y: 110, class: "s-chip", fill: i ? "#14203a" : WHITE, "text-anchor": "middle" }, g, label);
    g.classList.add("s-fb"); pop(g, 10700 + i * 450);
  });
  track(s2, [[4150, { opacity: 0, transform: at(120, 0) }], [4600, { opacity: 1, transform: at(0, 0) }], [12500, { opacity: 1, transform: at(0, 0) }], [12950, { opacity: 0, transform: at(-140, 0) }]]);

  // 장면 4: 검토 행이 쌓이고 체크가 그려진 뒤, 막대들이 로고로 모인다
  const s4 = el("g");
  [["이지희 · 새로 포함", BLUE], ["서수민 · 새로 포함", BLUE], ["안영민 · 제외", AMBER]].forEach(([label, color], i) => {
    const y = 86 + i * 108, g = el("g", {}, s4);
    el("rect", { x: 180, y, width: 600, height: 86, rx: 20, fill: "#223255" }, g);
    el("circle", { cx: 232, cy: y + 43, r: 22, fill: color }, g);
    el("text", { x: 276, y: y + 53, class: "s-row", fill: WHITE }, g, label);
    pop(el("circle", { cx: 726, cy: y + 43, r: 24, fill: WHITE, class: "s-fb" }, g), 14000 + i * 360);
    draw(el("path", { d: `M714 ${y + 44} l9 9 l17 -19`, fill: "none", stroke: "#16794a", "stroke-width": 6, "stroke-linecap": "round", "stroke-linejoin": "round" }, g), 14250 + i * 360, 350);
    track(g, [[12800 + i * 220, { opacity: 0, transform: at(560, 0) }], [13500 + i * 220, { opacity: 1, transform: at(0, 0) }],
      [15500 + i * 90, { opacity: 1, transform: at(0, 0) }], [15950 + i * 90, { opacity: 0, transform: at(-640, 0) }]]);
  });
  const logo = el("g", {}, s4);
  const tile = el("rect", { x: 424, y: 118, width: 112, height: 112, rx: 28, fill: WHITE, class: "s-fb" }, logo);
  track(tile, [[15900, { opacity: 0, transform: "rotate(-90deg) scale(.1)" }], [16500, { opacity: 1, transform: "rotate(0deg) scale(1.08)" }], [16700, { opacity: 1, transform: "rotate(0deg) scale(1)" }]]);
  draw(el("path", { d: "M452 146 V202 H508", fill: "none", stroke: "#14203a", "stroke-width": 7, "stroke-linecap": "round", "stroke-linejoin": "round" }, logo), 16450, 450);
  draw(el("path", { d: "M463 191 L501 153", fill: "none", stroke: "#8aa4dc", "stroke-width": 5, "stroke-linecap": "round" }, logo), 16700, 350);
  pop(el("circle", { cx: 495, cy: 177, r: 11, fill: "#4f82f0", class: "s-fb" }, logo), 16850);
  rise(el("text", { x: 480, y: 306, class: "s-word", fill: WHITE, "text-anchor": "middle" }, logo, "Rater Calibration Lens"), 16750);
  rise(el("text", { x: 480, y: 356, class: "s-label", fill: "#c3cbd6", "text-anchor": "middle" }, logo, "면담 명단, 확인하고 확정하세요"), 16950);
  track(s4, [[12650, { opacity: 0 }], [12850, { opacity: 1 }], [17650, { opacity: 1 }], [17950, { opacity: 0 }]]);

  // ── 재생기: 화면에 보일 때만 돌고, 멈춤·장면 이동 가능. 동작 줄이기 설정이면 정지 화면으로 본다 ──
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const play = root.querySelector("[data-play]"), bars = [...root.querySelectorAll("[data-scene]")];
  const title = root.querySelector(".story-title"), sub = root.querySelector(".story-sub");
  let userPaused = still, visible = false, shown = -1, raf = 0;
  const time = () => (Number(anims[0].currentTime) || 0) % T;
  const paint = () => {
    const t = time();
    let i = SCENES.length - 1; while (i > 0 && t < SCENES[i].at) i--;
    if (i !== shown) {
      shown = i; title.textContent = SCENES[i].title; sub.textContent = SCENES[i].sub;
      bars.forEach((b, j) => b.setAttribute("aria-current", String(j === i)));
    }
    const end = i + 1 < SCENES.length ? SCENES[i + 1].at : T;
    bars.forEach((b, j) => b.style.setProperty("--p", still ? (j === i ? 1 : 0) : j < i ? 1 : j > i ? 0 : (t - SCENES[i].at) / (end - SCENES[i].at)));
  };
  const loop = () => { paint(); raf = requestAnimationFrame(loop); };
  const sync = () => {
    const run = visible && !userPaused;
    anims.forEach((a) => (run ? a.play() : a.pause()));
    cancelAnimationFrame(raf);
    if (run) loop(); else paint();
    play.textContent = userPaused ? "재생" : "일시정지";
  };
  const seek = (ms) => { anims.forEach((a) => { a.currentTime = ms; }); paint(); };
  bars.forEach((b, j) => b.addEventListener("click", () => { seek(still || userPaused ? SCENES[j].still : SCENES[j].at); }));
  play.addEventListener("click", () => { userPaused = !userPaused; sync(); });
  if (still) play.hidden = true;
  root.classList.add("on");
  anims.forEach((a) => a.pause());
  seek(still ? SCENES[0].still : 0);
  if (window.IntersectionObserver) new IntersectionObserver((es) => { visible = es[es.length - 1].isIntersecting; sync(); }, { threshold: .35 }).observe(root);
  else { visible = true; sync(); }
})();
