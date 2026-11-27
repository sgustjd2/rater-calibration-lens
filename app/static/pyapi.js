// GitHub Pages 배포판 전용: 서버 대신 브라우저 안에서 Python(Pyodide)으로 같은 분석 코드를 돌린다.
// 서버 API와 같은 모양의 Response를 돌려주므로 app.js는 fetch와 같은 방식으로 쓴다.
// 데이터는 브라우저 밖으로 나가지 않는다. ponytail: 메인 스레드에서 실행 (500명 기준 1~3초 멈춤), 더 크면 Web Worker로 옮길 것.
(() => {
  const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
  const PY_FILES = ["__init__.py", "analysis.py", "demo.py", "pybridge.py"];
  let booting = null;

  const loadScript = (src) => new Promise((res, rej) => {
    const s = document.createElement("script");
    s.src = src; s.onload = res; s.onerror = () => rej(new Error("분석 엔진을 내려받지 못했습니다 (네트워크 확인)"));
    document.head.append(s);
  });

  function boot(onStep = () => {}) {
    if (booting) return booting;
    booting = (async () => {
      onStep("분석 엔진 내려받는 중 · 처음 한 번만, 20초 안팎");
      await loadScript(PYODIDE + "pyodide.js");
      const py = await window.loadPyodide({ indexURL: PYODIDE });
      onStep("통계 패키지 준비 중 · statsmodels·pandas");
      await py.loadPackage(["numpy", "pandas", "scipy", "patsy", "statsmodels", "micropip"]);
      py.FS.mkdirTree("/home/pyodide/app");
      for (const f of PY_FILES) {
        const r = await fetch(`py/${f}`);
        if (!r.ok) throw new Error(`분석 코드를 불러오지 못했습니다: ${f}`);
        py.FS.writeFile(`/home/pyodide/app/${f}`, await r.text());
      }
      py.runPython("import sys; sys.path.insert(0, '/home/pyodide')");
      const bridge = py.pyimport("app.pybridge");
      onStep("");
      return { py, bridge };
    })();
    booting.catch(() => { booting = null; }); // 실패하면 다음 요청에서 다시 시도
    return booting;
  }

  const asResponse = (text) => {
    const { status, body } = JSON.parse(text);
    return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  };

  async function call(path, init = {}) {
    if (path === "/api/evidence") return fetch("../api/evidence.json");
    const { py, bridge } = await boot();
    if (path === "/api/demo") return asResponse(bridge.demo_json());
    if (path === "/api/analyze/rows") return asResponse(bridge.analyze_rows_json(init.body));
    if (path === "/api/analyze") {
      const file = init.body.get("file");
      if (/\.xlsx$/i.test(file.name)) { // openpyxl은 Pyodide 기본 묶음에 없어 처음 쓸 때 설치
        const micropip = py.pyimport("micropip");
        await micropip.install("openpyxl");
      }
      return asResponse(bridge.analyze_file_json(file.name, new Uint8Array(await file.arrayBuffer())));
    }
    return new Response(JSON.stringify({ detail: "지원하지 않는 요청" }), { status: 404 });
  }

  window.RCLPy = { boot, call };
})();
