"""평가자 효과 보정 분석. 근거: _reference/기말제출물/analysis/run_analysis.py (모형·REML·optimizer·경계 처리 동일)."""
from __future__ import annotations

import math
import warnings

import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.formula.api as smf

REQUIRED = ["employee_id", "rater_id", "department", "job_level", "tenure_years", "rating_score"]
OPTIONAL = ["goal_difficulty", "prior_score"]  # prior_score: 현재 평가자와 무관하게 배정 전에 측정한 직전 성과 지표
NAMES = ["employee_name", "rater_name"]  # 선택: 화면 표시용 이름. 모형에는 쓰지 않음
MODEL_SPECS = {
    "unadjusted": "rating_score ~ 1",
    "baseline": "rating_score ~ C(department) + C(job_level) + tenure_years",
    "goal_difficulty": "rating_score ~ C(department) + C(job_level) + tenure_years + goal_difficulty",
}
MODEL_LABELS = {"unadjusted": "통제 없음", "baseline": "기본 통제", "goal_difficulty": "목표 난이도 추가"}
CUTOFFS = (10, 20, 30)
FIT_METHODS = ["bfgs", "powell", "cg"]
MAX_ITER = 200
MIN_PER_RATER = 5
MIN_DISTINCT_SCORES = 10  # 이보다 적으면 등급형 점수로 보고 동점 경고
# 현업 HRIS 내보내기의 한글 열 이름 → 표준 열 이름. 공백 제거·소문자로 비교한다.
ALIASES = {
    "employee_id": ["사번", "직원번호", "사원번호", "임직원번호", "직원id"],
    "employee_name": ["성명", "이름", "직원명", "사원명"],
    "rater_id": ["평가자사번", "평가자id", "평가자번호", "평가자코드"],
    "rater_name": ["평가자명", "평가자이름", "평가자성명"],
    "department": ["부서", "부서명", "소속", "소속부서", "조직"],
    "job_level": ["직급", "직위"],
    "tenure_years": ["근속연수", "근속년수", "근속", "근속(년)"],
    "rating_score": ["평가점수", "점수", "종합점수", "평가결과점수"],
    "goal_difficulty": ["목표난이도"],
    "prior_score": ["직전성과", "직전성과점수", "전년도성과", "전년도점수", "이전성과"],
}
_ALIAS = {k.lower(): std for std, keys in ALIASES.items() for k in keys}
# 분석에 필요 없는 개인식별정보 열 이름 (공백 제거·소문자 비교). 있어도 쓰지 않고 결과에 담지 않는다.
IDENT_COLS = {"주민등록번호", "주민번호", "전화", "전화번호", "휴대폰", "휴대전화", "연락처", "이메일", "email", "e-mail", "생년월일", "주소", "phone", "mobile"}
INCL_DRAWS, INCL_SEED = 1000, 20261207


def _rename_aliases(raw: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """표준 열이 없을 때만 한글 별칭을 표준 이름으로 바꾼다."""
    ren, skipped = {}, []
    for c in raw.columns:
        std = _ALIAS.get(str(c).replace(" ", "").lower())
        if not std:
            continue
        if std not in raw.columns and std not in ren.values():
            ren[c] = std
        else:
            skipped.append(f"{c}({std} 후보)")
    return raw.rename(columns=ren), [f"{k}→{v}" for k, v in ren.items()], skipped


class ValidationError(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def _rows(mask: pd.Series) -> str:
    idx = [str(i + 2) for i in np.flatnonzero(mask.to_numpy())[:5]]  # 헤더 1행 + 1-based
    more = " 외" if mask.sum() > 5 else ""
    return f"{', '.join(idx)}행{more}"


def validate(raw: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """정제된 데이터와 경고 목록 반환. 차단 오류는 ValidationError."""
    errors: list[str] = []
    warns: list[str] = []
    raw, renamed, skipped = _rename_aliases(raw)
    if renamed:
        warns.append(f"한글 열 이름을 인식했습니다: {', '.join(renamed)}")
    if skipped:
        warns.append(f"같은 항목 후보가 여러 열이라 다음 열은 쓰지 않았습니다: {', '.join(skipped)}. 맞는 열인지 확인하세요")
    missing = [c for c in REQUIRED if c not in raw.columns]
    if missing:
        raise ValidationError([f"필수 열이 없습니다: {', '.join(missing)}"])
    cols = REQUIRED + [c for c in OPTIONAL + NAMES if c in raw.columns]
    df = raw[cols].copy()  # 정답 성과 열 등 목록 밖 열은 여기서 버린다 (prd.md 4절)
    for c in ["employee_id", "rater_id", "department", "job_level"]:
        df[c] = df[c].astype("string").str.strip()
    for c in NAMES:
        if c in df:
            df[c] = df[c].astype("string").str.strip().fillna("")
    for c in ["tenure_years", "rating_score"]:
        num = pd.to_numeric(df[c], errors="coerce")
        bad = (num.isna() & df[c].notna()) | num.isin([np.inf, -np.inf])  # inf는 숫자로 읽히지만 쓸 수 없는 값
        if bad.any():
            errors.append(f"{c}에 숫자가 아닌 값이 있습니다 ({_rows(bad)})")
        df[c] = num
    for c in REQUIRED:
        na = raw[c].isna() if c in ("tenure_years", "rating_score") else df[c].isna()  # 숫자 열은 원래 빈 칸만 결측
        if na.any():
            errors.append(f"{c}에 결측값이 있습니다 ({_rows(na)})")
    if "goal_difficulty" in df:
        gd = pd.to_numeric(df["goal_difficulty"], errors="coerce")
        if gd.isna().any():
            warns.append("goal_difficulty에 비어 있거나 숫자가 아닌 값이 있어 '목표 난이도 추가' 모형을 생략합니다.")
            df = df.drop(columns="goal_difficulty")
        else:
            df["goal_difficulty"] = gd
    if "prior_score" in df:
        ps = pd.to_numeric(df["prior_score"], errors="coerce")
        if ps.isna().any() or not np.isfinite(ps).all():
            warns.append("prior_score에 비어 있거나 숫자가 아닌 값이 있어 배정 진단을 생략합니다.")
            df = df.drop(columns="prior_score")
        else:
            df["prior_score"] = ps
    ident = [str(c) for c in raw.columns if str(c).replace(" ", "").lower() in IDENT_COLS]
    if ident:
        warns.append(f"식별정보로 보이는 열({', '.join(ident)})이 있습니다. 분석에 쓰지 않고 결과에도 담지 않지만, 올리기 전에 파일에서 지우는 것이 안전합니다.")
    dup = df["employee_id"].duplicated(keep=False) & df["employee_id"].notna()
    if dup.any():
        errors.append(f"employee_id 중복이 있습니다 ({_rows(dup)})")
    if df["rater_id"].nunique() < 2:
        errors.append("평가자가 2명 이상이어야 평가자 효과를 추정할 수 있습니다.")
    if errors:
        raise ValidationError(errors)
    per = df.groupby("rater_id").size()
    if per.min() < MIN_PER_RATER:
        warns.append(f"평가자당 인원이 {MIN_PER_RATER}명 미만인 평가자가 {int((per < MIN_PER_RATER).sum())}명 있습니다. 해당 평가자 효과는 불안정합니다.")
    out = ~df["rating_score"].between(1, 5)
    if out.any():
        warns.append(f"rating_score가 1~5 범위를 벗어난 값이 {int(out.sum())}건 있습니다.")
    distinct = int(df["rating_score"].nunique())
    if distinct < MIN_DISTINCT_SCORES:
        warns.append(f"점수 종류가 {distinct}개뿐입니다 (등급형 점수로 보임). 동점이 많아 면담 경계에서 사번 순으로 갈리는 인원이 생기므로 경계 근처는 사람이 확인하세요.")
    return df.reset_index(drop=True), warns


def fit_random_intercept(df: pd.DataFrame, formula: str) -> dict:
    """랜덤절편 MixedLM. status: ok | boundary_zero | failed."""
    last_error = ""
    model = smf.mixedlm(formula, data=df, groups=df["rater_id"], re_formula="1", missing="raise")
    for method in FIT_METHODS:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                result = model.fit(reml=True, method=method, maxiter=MAX_ITER, disp=False)
            if not bool(getattr(result, "converged", False)):
                last_error = f"{method}: 수렴하지 않음"
                continue
            cov = np.asarray(result.cov_re, dtype=float)
            rv = float(cov[0, 0]) if cov.size else float("nan")
            resid = float(result.scale)
            if not np.isfinite(rv) or not np.isfinite(resid) or resid <= 0 or rv < -1e-10:
                last_error = f"{method}: 분산 추정값 이상"
                continue
            if rv <= 0:
                return {"status": "boundary_zero", "rater_variance": 0.0, "residual_variance": resid,
                        "effects": {str(k): 0.0 for k in df["rater_id"].unique()}, "effect_se": {}, "optimizer": method}
            effects = {str(g): float(np.asarray(v, dtype=float).ravel()[0]) for g, v in result.random_effects.items()}
            if len(effects) != df["rater_id"].nunique() or not all(np.isfinite(list(effects.values()))):
                last_error = f"{method}: 평가자 효과 산출 불완전"
                continue
            # 평가자 효과의 조건부 표준오차 (statsmodels random_effects_cov). 적합·보정 계산에는 쓰지 않고 표시용.
            try:  # 표시용 값이 실패해도 적합 결과(optimizer 선택)는 바뀌지 않게 따로 감싼다
                ses = {str(g): float(np.sqrt(max(np.asarray(c, dtype=float).ravel()[0], 0.0))) for g, c in result.random_effects_cov.items()}
            except Exception:  # noqa: BLE001
                ses = {}
            return {"status": "ok", "rater_variance": rv, "residual_variance": resid, "effects": effects, "effect_se": ses, "optimizer": method}
        except Exception as exc:  # noqa: BLE001 — optimizer별 실패는 다음 방법으로 재시도
            last_error = f"{method}: {type(exc).__name__}: {str(exc)[:200]}"
    return {"status": "failed", "error": last_error}


def bottom_rank(ids: pd.Series, score: pd.Series) -> np.ndarray:
    """점수 오름차순, 동점은 id 오름차순. 1 = 최하위."""
    order = pd.DataFrame({"id": ids.to_numpy(), "s": score.to_numpy()}).sort_values(["s", "id"], kind="mergesort").index
    rank = np.empty(len(ids), dtype=int)
    rank[order] = np.arange(1, len(ids) + 1)
    return rank


def _num(x) -> float | None:
    return None if x is None or not np.isfinite(x) else float(x)


def calibration_gain(tau2: float, c: float, w: float, n: float) -> tuple[float, float]:
    """보정이 평균제곱오차를 줄이는 정도 (이론 근사). tau2: 평가자 분산, c: 평가자 담당 직원들의 성과 몫 분산(무작위 수준 초과),
    w: 평가자 안 점수 분산, n: 평가자당 인원. 반환: (수축계수 λ, 오차 감소량). 감소량 > 0이면 이득, C < τ·√(τ²+2W/n)와 같은 조건."""
    lam = (tau2 + c) / (tau2 + c + w / n)
    return lam, tau2 - ((1 - lam) ** 2 * tau2 + lam ** 2 * c)


def inclusion_probability(df: pd.DataFrame, effects: dict, ses: dict, ks: dict[int, int]) -> dict[int, np.ndarray]:
    """평가자 효과의 추정 불확실성(조건부 SE)을 반영해 보정 하위 k명에 들 확률을 구한다. 고정 시드, 동점은 사번 순."""
    rng = np.random.default_rng(INCL_SEED)
    names = sorted(effects)
    idx = pd.Categorical(df["rater_id"], categories=names).codes
    mean = np.array([effects[r] for r in names])
    sd = np.array([ses.get(r, 0.0) for r in names])
    y = df["rating_score"].to_numpy(float)
    id_rank = df["employee_id"].rank(method="first").to_numpy()
    out = {c: np.zeros(len(df)) for c in ks}
    for _ in range(INCL_DRAWS):
        order = np.lexsort((id_rank, y - rng.normal(mean, sd)[idx]))
        for c, k in ks.items():
            out[c][order[:k]] += 1
    return {c: v / INCL_DRAWS for c, v in out.items()}


def assignment_check(df: pd.DataFrame) -> dict | None:
    """직전 성과 지표가 평가자별로 우연 이상으로 다르면(일원분산분석 p<.05) 성과 관련 배정을 의심한다.
    모의실험(500명·25명)에서 무작위 배정의 오경보 5%, 성과순 집단 절반이 유지되는 배정의 탐지 100%."""
    if "prior_score" not in df:
        return None
    groups = [g.to_numpy(float) for _, g in df.groupby("rater_id")["prior_score"]]
    total = ((df["prior_score"] - df["prior_score"].mean()) ** 2).sum()
    if total <= 0 or len(df) <= len(groups):
        return None
    between = sum(len(g) * (g.mean() - df["prior_score"].mean()) ** 2 for g in groups)
    p = float(stats.f_oneway(*groups).pvalue)
    if not np.isfinite(p):
        return None
    return {"p": p, "eta2": float(between / total), "expected_eta2": (len(groups) - 1) / (len(df) - 1), "flag": p < 0.05}


def tradeoff(models: list[dict], n: int, raters: int) -> dict | None:
    """기본 통제모형의 보정 손익분기: 평가자 평균에 섞인 성과 차이의 SD가 이 값 미만이어야 보정이 이득(근사)."""
    m = next((x for x in models if x["model"] == "baseline" and x["status"] == "ok"), None)
    if not m:
        return None
    tau2, w, per = m["rater_variance"], m["residual_variance"], n / raters
    return {"tau2": tau2, "w": w, "n": per, "c_star_sd": math.sqrt(math.sqrt(tau2) * math.sqrt(tau2 + 2 * w / per))}


def analyze(raw: pd.DataFrame) -> dict:
    df, warns = validate(raw)
    n = len(df)
    # 입력 열을 그대로 돌려줘 화면에서 점수를 고친 뒤 다시 분석할 수 있게 한다 (/api/analyze/rows)
    extra = [c for c in ["employee_name", "rater_name", "tenure_years", "goal_difficulty", "prior_score"] if c in df]
    emp = df[["employee_id", "rater_id", "department", "job_level", "rating_score"] + extra].copy()
    rater_names = df.groupby("rater_id")["rater_name"].first().to_dict() if "rater_name" in df else {}
    emp["raw_rank"] = bottom_rank(df["employee_id"], df["rating_score"])
    grp = df.groupby("rater_id")["rating_score"].agg(["size", "mean"])
    models = []
    for name, formula in MODEL_SPECS.items():
        if name == "goal_difficulty" and "goal_difficulty" not in df:
            continue
        fit = fit_random_intercept(df, formula)
        m = {"model": name, "label": MODEL_LABELS[name], "formula": formula, "status": fit["status"]}
        if fit["status"] == "failed":
            m["error"] = fit["error"]
            models.append(m)
            continue
        rv, resid, eff = fit["rater_variance"], fit["residual_variance"], fit["effects"]
        adj = df["rating_score"] - df["rater_id"].map(eff).astype(float)
        emp[f"adj_{name}"] = adj.round(4)
        emp[f"rank_{name}"] = bottom_rank(df["employee_id"], adj)
        if name == "baseline" and fit["effect_se"]:  # SE가 없으면(경계 적합 등) 확률이 0/1로 보이므로 표시하지 않는다
            probs = inclusion_probability(df, eff, fit["effect_se"], {c: int(round(n * c / 100)) for c in CUTOFFS})
            for c, v in probs.items():
                emp[f"incl_{c}"] = np.round(v, 3)
        cut = {}
        for c in CUTOFFS:
            k = int(round(n * c / 100))
            overlap = int(((emp["raw_rank"] <= k) & (emp[f"rank_{name}"] <= k)).sum())
            rho = df["rating_score"].corr(adj, method="spearman") if adj.std() > 0 else float("nan")
            cut[str(c)] = {"k": k, "overlap": overlap, "turnover": 1 - overlap / k if k else 0.0, "spearman": _num(rho)}
        m.update({
            "rater_variance": rv, "rater_sd": math.sqrt(rv), "residual_variance": resid,
            "icc": rv / (rv + resid), "optimizer": fit["optimizer"], "cutoffs": cut,
            "raters": [{"rater_id": r, "rater_name": str(rater_names.get(r, "")), "n": int(grp.loc[r, "size"]), "raw_mean": float(grp.loc[r, "mean"]),
                        "effect": eff[r], "adjusted_mean": float(grp.loc[r, "mean"] - eff[r]),
                        # 뚜렷함: |효과| ≥ 1.96 × 조건부 SE. 평가자 교육·근거 확인 우선순위용 표시이며 검정이 아니다.
                        "effect_se": fit["effect_se"].get(r, 0.0),
                        "clear": bool(fit["effect_se"].get(r, 0.0) > 0 and abs(eff[r]) >= 1.96 * fit["effect_se"][r])} for r in grp.index],
        })
        models.append(m)
    per = grp["size"]
    return {
        "profile": {"n": n, "raters": int(len(grp)), "departments": int(df["department"].nunique()),
                    "levels": int(df["job_level"].nunique()), "min_per_rater": int(per.min()), "max_per_rater": int(per.max())},
        "warnings": warns,
        "assignment_check": assignment_check(df),
        "tradeoff": tradeoff(models, n, int(len(grp))),
        "models": models,
        "employees": emp.to_dict(orient="records"),
    }
