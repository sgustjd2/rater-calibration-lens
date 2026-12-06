from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
import warnings
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import scipy
import statsmodels
import statsmodels.formula.api as smf


ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parents[1]
RESULTS = OUT / "results"
SOURCE = ROOT / "project#5" / "5_PAproject_5_4_rater.xlsx"
SHEET = "rating_data"
SEED_PILOT = 20261020
SEED_FINAL = 20261101
N_RATERS = 25
SIM_RATER_SD = (0.0, 0.15, 0.35)
SIM_SIZES = (500, 1000)
SCORE_MEAN = 4.08
PERF_BETA = 0.40
ERROR_SD = 0.30
MODEL_SPECS = {
    "unadjusted": "rating_score ~ 1",
    "baseline": "rating_score ~ C(department) + C(job_level) + tenure_years",
    "goal_difficulty": "rating_score ~ C(department) + C(job_level) + tenure_years + goal_difficulty",
}
MODEL_LABELS = {
    "unadjusted": "통제 없음",
    "baseline": "기본 통제",
    "goal_difficulty": "목표 난이도 추가",
}
CUTOFFS = (0.10, 0.20, 0.30)
FIT_METHODS = ["bfgs", "powell", "cg"]
MAX_ITER = 200
CHECKPOINT_EVERY = 20


@dataclass
class FitSummary:
    status: str
    converged: bool
    rater_variance: float | None
    residual_variance: float | None
    icc: float | None
    effects: dict[str, float]
    warning_count: int
    warning_kinds: str
    optimizer: str
    attempts: int
    error: str = ""


def json_safe(value: Any) -> Any:
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, Path):
        return str(value)
    raise TypeError(type(value).__name__)


def load_data() -> pd.DataFrame:
    if not SOURCE.exists():
        raise FileNotFoundError(f"수업자료 파일을 찾지 못했습니다: {SOURCE}")
    df = pd.read_excel(SOURCE, sheet_name=SHEET, engine="openpyxl")
    required = ["employee_id", "rater_id", "department", "job_level", "age", "tenure_years", "goal_difficulty", "performance_true", "rating_score"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"필수 변수가 없습니다: {missing}")
    if df[required].isna().any().any():
        raise ValueError("필수 변수에 결측값이 있습니다. 계획서에서는 결측이 없다고 기록했으므로 원자료를 확인하세요.")
    if df["employee_id"].duplicated().any():
        raise ValueError("employee_id 중복이 발견되었습니다.")
    for c in ["rating_score", "age", "tenure_years", "goal_difficulty", "performance_true"]:
        df[c] = pd.to_numeric(df[c], errors="raise")
    for c in ["employee_id", "rater_id", "department", "job_level"]:
        df[c] = df[c].astype(str)
    if df["rater_id"].nunique() != N_RATERS:
        raise ValueError(f"평가자 수가 계획값 {N_RATERS}와 다릅니다: {df['rater_id'].nunique()}")
    if not df["rating_score"].between(1, 5).all():
        raise ValueError("rating_score가 1~5 범위를 벗어납니다.")
    return df


def fit_random_intercept(df: pd.DataFrame, formula: str) -> tuple[FitSummary, Any | None]:
    all_warnings: list[warnings.WarningMessage] = []
    last_error = ""
    model = smf.mixedlm(formula, data=df, groups=df["rater_id"], re_formula="1", missing="raise")
    for attempt, method in enumerate(FIT_METHODS, start=1):
        caught: list[warnings.WarningMessage] = []
        try:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                result = model.fit(reml=True, method=method, maxiter=MAX_ITER, disp=False)
            all_warnings.extend(caught)
            if not bool(getattr(result, "converged", False)):
                last_error = f"{method}: optimizer did not converge"
                continue
            cov = np.asarray(result.cov_re, dtype=float)
            rater_variance = float(cov[0, 0]) if cov.size else float("nan")
            residual_variance = float(result.scale)
            if not np.isfinite(rater_variance) or not np.isfinite(residual_variance) or residual_variance <= 0 or rater_variance < -1e-10:
                last_error = f"{method}: invalid variance estimate"
                continue
            status = "boundary_zero" if rater_variance <= 0 else "ok"
            if status == "boundary_zero":
                rater_variance = 0.0
                effects: dict[str, float] = {str(k): 0.0 for k in df["rater_id"].unique()}
            else:
                effects = {}
                for group, value in result.random_effects.items():
                    arr = np.asarray(value, dtype=float).ravel()
                    if arr.size != 1 or not np.isfinite(arr[0]):
                        status = "invalid_random_effect"
                        effects = {}
                        break
                    effects[str(group)] = float(arr[0])
                if status == "ok" and len(effects) != df["rater_id"].nunique():
                    status = "incomplete_random_effects"
                    effects = {}
            if status not in {"ok", "boundary_zero"}:
                last_error = f"{method}: {status}"
                continue
            denom = rater_variance + residual_variance
            icc = float(rater_variance / denom) if np.isfinite(denom) and denom > 0 else None
            kinds = sorted({type(w.message).__name__ for w in all_warnings})
            summary = FitSummary(status, True, rater_variance, residual_variance, icc, effects, len(all_warnings), ";".join(kinds), method, attempt)
            return summary, result
        except Exception as exc:
            all_warnings.extend(caught)
            last_error = f"{method}: {type(exc).__name__}: {str(exc)[:250]}"
    kinds = sorted({type(w.message).__name__ for w in all_warnings})
    summary = FitSummary("exception", False, None, None, None, {}, len(all_warnings), ";".join(kinds), "none", len(FIT_METHODS), last_error)
    return summary, None


def rank_bottom(df: pd.DataFrame, score: pd.Series, k: int, id_col: str = "employee_id") -> set[Any]:
    frame = pd.DataFrame({"id": df[id_col].to_numpy(), "score": np.asarray(score, dtype=float)})
    return set(frame.sort_values(["score", "id"], ascending=[True, True], kind="mergesort").head(k)["id"].tolist())


def ranking_metrics(df: pd.DataFrame, raw: pd.Series, adjusted: pd.Series, cutoff: float, id_col: str = "employee_id") -> dict[str, Any]:
    n = len(df)
    k = int(round(n * cutoff))
    raw_set = rank_bottom(df, raw, k, id_col)
    adj_set = rank_bottom(df, adjusted, k, id_col)
    overlap = len(raw_set & adj_set)
    corr = float(pd.Series(raw).corr(pd.Series(adjusted), method="spearman")) if np.std(raw) > 0 and np.std(adjusted) > 0 else float("nan")
    return {"k": k, "overlap": overlap, "turnover": 1 - overlap / k, "spearman": corr, "raw_set": raw_set, "adjusted_set": adj_set}


def describe_data(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    fields = ["rating_score", "age", "tenure_years", "goal_difficulty", "performance_true"]
    desc = df[fields].describe().T.reset_index().rename(columns={"index": "variable"})
    profile = pd.DataFrame([
        {"항목": "직원 수", "값": len(df)},
        {"항목": "평가자 수", "값": df["rater_id"].nunique()},
        {"항목": "부서 수", "값": df["department"].nunique()},
        {"항목": "직급 수", "값": df["job_level"].nunique()},
        {"항목": "직원 ID 중복", "값": int(df["employee_id"].duplicated().sum())},
        {"항목": "필수 변수 결측 수", "값": int(df.isna().sum().sum())},
        {"항목": "평가점수 5점 응답", "값": int((df["rating_score"] == 5).sum())},
        {"항목": "평가점수 고유값 수", "값": df["rating_score"].nunique()},
        {"항목": "평가자당 최소 인원", "값": int(df.groupby("rater_id").size().min())},
        {"항목": "평가자당 최대 인원", "값": int(df.groupby("rater_id").size().max())},
    ])
    return desc, profile


def run_actual(df: pd.DataFrame) -> dict[str, Any]:
    employee = df.copy()
    summary_rows: list[dict[str, Any]] = []
    rater_tables: list[pd.DataFrame] = []
    main_result: Any | None = None
    for model_name, formula in MODEL_SPECS.items():
        fit, result = fit_random_intercept(df, formula)
        row: dict[str, Any] = {
            "model": model_name,
            "model_label": MODEL_LABELS[model_name],
            "formula": formula,
            "status": fit.status,
            "converged": fit.converged,
            "n": len(df),
            "raters": df["rater_id"].nunique(),
            "rater_variance": fit.rater_variance,
            "rater_sd": math.sqrt(max(fit.rater_variance, 0)) if fit.rater_variance is not None and np.isfinite(fit.rater_variance) else None,
            "residual_variance": fit.residual_variance,
            "icc": fit.icc,
            "warning_count": fit.warning_count,
            "warning_kinds": fit.warning_kinds,
            "optimizer": fit.optimizer,
            "optimizer_attempts": fit.attempts,
            "error": fit.error,
        }
        if fit.status not in {"ok", "boundary_zero"}:
            summary_rows.append(row)
            continue
        corrected = employee["rating_score"] - employee["rater_id"].map(fit.effects).astype(float)
        employee[f"adjusted_{model_name}"] = corrected
        if model_name == "baseline":
            main_result = result
        for cutoff in CUTOFFS:
            metric = ranking_metrics(employee, employee["rating_score"], corrected, cutoff)
            row.update({f"k_{int(cutoff*100)}": metric["k"], f"turnover_{int(cutoff*100)}": metric["turnover"], f"spearman_{int(cutoff*100)}": metric["spearman"], f"overlap_{int(cutoff*100)}": metric["overlap"]})
        summary_rows.append(row)
        rater = df.groupby("rater_id", observed=True).agg(n=("employee_id", "size"), raw_mean=("rating_score", "mean"), raw_sd=("rating_score", "std")).reset_index()
        rater["model"] = model_name
        rater["model_label"] = MODEL_LABELS[model_name]
        rater["estimated_intercept"] = rater["rater_id"].map(fit.effects)
        rater["adjusted_mean"] = rater["raw_mean"] - rater["estimated_intercept"]
        rater["rater_variance"] = fit.rater_variance
        rater_tables.append(rater)
    if main_result is None:
        raise RuntimeError("주분석 기본 통제모형을 적합하지 못했습니다. 실패 원인을 확인해야 최종 결과를 만들 수 있습니다.")
    # Use source ID order as the fixed tie rule for observed records.
    employee.insert(0, "source_row_order", np.arange(1, len(employee) + 1))
    employee.to_csv(RESULTS / "actual_employee_rankings.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(summary_rows).to_csv(RESULTS / "actual_model_summary.csv", index=False, encoding="utf-8-sig")
    if rater_tables:
        pd.concat(rater_tables, ignore_index=True).to_csv(RESULTS / "actual_rater_effects.csv", index=False, encoding="utf-8-sig")
    return {"summary": summary_rows, "rater_effects": pd.concat(rater_tables, ignore_index=True) if rater_tables else pd.DataFrame(), "employee": employee}


def balanced_labels(n: int, rng: np.random.Generator) -> np.ndarray:
    if n % N_RATERS:
        raise ValueError(f"직원 수 {n}은 평가자 수 {N_RATERS}로 나누어 떨어져야 합니다.")
    labels = np.repeat(np.array([f"R{i:02d}" for i in range(1, N_RATERS + 1)]), n // N_RATERS)
    return rng.permutation(labels)


def assign_raters(perf: np.ndarray, n: int, mode: str, rng: np.random.Generator) -> np.ndarray:
    labels = balanced_labels(n, rng)
    if mode == "random":
        return labels
    order = np.argsort(perf, kind="mergesort")
    rank_groups = np.array_split(order, N_RATERS)
    free_labels: list[str] = []
    free_slots: list[int] = []
    for group in rank_groups:
        permuted = rng.permutation(group)
        keep_count = len(group) // 2
        keep = permuted[:keep_count]
        free = permuted[keep_count:]
        free_slots.extend(int(x) for x in free)
        free_labels.extend(str(labels[x]) for x in free)
    if len(free_slots) != len(free_labels):
        raise AssertionError("고정/재배정 라벨 수가 일치하지 않습니다.")
    shuffled = rng.permutation(np.asarray(free_labels, dtype=object))
    assigned = labels.astype(object).copy()
    assigned[np.asarray(free_slots, dtype=int)] = shuffled
    counts = pd.Series(assigned).value_counts()
    if len(counts) != N_RATERS or counts.nunique() != 1:
        raise AssertionError(f"비무작위 배정 후 평가자 정원이 달라졌습니다: {counts.to_dict()}")
    return assigned.astype(str)


def simulate_one(source: pd.DataFrame, scenario: dict[str, Any], rep: int, seed_base: int) -> list[dict[str, Any]]:
    seed = np.random.SeedSequence([seed_base, scenario["scenario_index"], rep])
    rng = np.random.default_rng(seed)
    n = int(scenario["n"])
    sampled = source.iloc[rng.integers(0, len(source), size=n)].reset_index(drop=True).copy()
    mu_y = float(source["performance_true"].mean())
    sd_y = float(source["performance_true"].std(ddof=0))
    y_std = (sampled["performance_true"].to_numpy(dtype=float) - mu_y) / sd_y
    raters = assign_raters(sampled["performance_true"].to_numpy(dtype=float), n, scenario["assignment"], rng)
    rater_effect_values = rng.normal(0.0, float(scenario["rater_sd"]), size=N_RATERS)
    rater_effect_map = {f"R{i:02d}": rater_effect_values[i - 1] for i in range(1, N_RATERS + 1)}
    e = rng.normal(0.0, ERROR_SD, size=n)
    synthetic_score = np.round(np.clip(SCORE_MEAN + PERF_BETA * y_std + np.array([rater_effect_map[r] for r in raters]) + e, 1, 5), 2)
    synthetic_ids = rng.permutation(np.arange(1, n + 1))
    sim = sampled[["department", "job_level", "age", "tenure_years", "goal_difficulty"]].copy()
    sim["performance_true"] = sampled["performance_true"].to_numpy(dtype=float)
    sim["rater_id"] = raters
    sim["rating_score"] = synthetic_score
    sim["employee_id"] = [f"S{x:05d}" for x in synthetic_ids]
    sim["tie_id"] = synthetic_ids
    records: list[dict[str, Any]] = []
    for model_name, formula in MODEL_SPECS.items():
        fit, _ = fit_random_intercept(sim, formula)
        base: dict[str, Any] = {
            "stage": scenario["stage"], "scenario_index": scenario["scenario_index"], "scenario": scenario["scenario"],
            "rep": rep, "n": n, "rater_sd_true": scenario["rater_sd"], "assignment": scenario["assignment"],
            "model": model_name, "model_label": MODEL_LABELS[model_name], "fit_status": fit.status,
            "converged": fit.converged, "rater_variance_hat": fit.rater_variance, "residual_variance_hat": fit.residual_variance,
            "icc_hat": fit.icc, "warning_count": fit.warning_count, "warning_kinds": fit.warning_kinds,
            "optimizer": fit.optimizer, "optimizer_attempts": fit.attempts,
            "fit_error": fit.error,
        }
        if fit.status in {"ok", "boundary_zero"}:
            corrected = sim["rating_score"] - sim["rater_id"].map(fit.effects).astype(float)
            for cutoff in CUTOFFS:
                k = int(round(n * cutoff))
                selected = rank_bottom(sim, corrected, k, "tie_id")
                true_set = rank_bottom(sim, sim["performance_true"], k, "tie_id")
                raw_set = rank_bottom(sim, sim["rating_score"], k, "tie_id")
                error_adjusted = 1.0 - len(selected & true_set) / k
                error_raw = 1.0 - len(raw_set & true_set) / k
                suffix = int(cutoff * 100)
                base[f"raw_error_{suffix}"] = error_raw
                base[f"adjusted_error_{suffix}"] = error_adjusted
                base[f"delta_{suffix}"] = error_adjusted - error_raw
                base[f"turnover_{suffix}"] = 1.0 - len(selected & raw_set) / k
            records.append(base)
        else:
            for cutoff in CUTOFFS:
                suffix = int(cutoff * 100)
                base[f"raw_error_{suffix}"] = np.nan
                base[f"adjusted_error_{suffix}"] = np.nan
                base[f"delta_{suffix}"] = np.nan
                base[f"turnover_{suffix}"] = np.nan
            records.append(base)
    return records


def scenarios(stage: str) -> list[dict[str, Any]]:
    result = []
    index = 0
    for n in SIM_SIZES:
        for r_sd in SIM_RATER_SD:
            for assignment in ("random", "partial_nonrandom"):
                index += 1
                result.append({
                    "stage": stage, "scenario_index": index,
                    "scenario": f"N{n}_SD{r_sd:.2f}_{assignment}",
                    "n": n, "rater_sd": r_sd, "assignment": assignment,
                })
    return result


def write_checkpoint(rows: list[dict[str, Any]], path: Path) -> None:
    if not rows:
        return
    new = pd.DataFrame(rows)
    if path.exists():
        old = pd.read_csv(path)
        new = pd.concat([old, new], ignore_index=True)
    new = new.drop_duplicates(["stage", "scenario", "rep", "model"], keep="last")
    tmp = path.with_suffix(".tmp.csv")
    new.to_csv(tmp, index=False, encoding="utf-8-sig")
    os.replace(tmp, path)


def run_simulation(source: pd.DataFrame, stage: str, reps: int, seed_base: int) -> None:
    path = RESULTS / "simulation_runs.csv"
    existing: set[tuple[str, str, int]] = set()
    if path.exists():
        prior = pd.read_csv(path)
        existing = set(zip(prior["stage"].astype(str), prior["scenario"].astype(str), prior["rep"].astype(int)))
    pending: list[dict[str, Any]] = []
    done = 0
    start = time.perf_counter()
    for scenario in scenarios(stage):
        scenario_start = time.perf_counter()
        for rep in range(1, reps + 1):
            if (stage, scenario["scenario"], rep) in existing:
                continue
            pending.extend(simulate_one(source, scenario, rep, seed_base))
            done += 1
            if done % CHECKPOINT_EVERY == 0:
                write_checkpoint(pending, path)
                pending.clear()
        if pending:
            write_checkpoint(pending, path)
            pending.clear()
        print(f"{stage} {scenario['scenario']} 완료: {time.perf_counter()-scenario_start:.1f}s", flush=True)
    write_checkpoint(pending, path)
    print(f"{stage} 전체 완료: {done}개 신규 반복, {time.perf_counter()-start:.1f}s", flush=True)


def summarize_simulation() -> tuple[pd.DataFrame, pd.DataFrame]:
    path = RESULTS / "simulation_runs.csv"
    if not path.exists():
        return pd.DataFrame(), pd.DataFrame()
    runs = pd.read_csv(path)
    rows = []
    for (stage, scenario, n, rater_sd, assignment, model, model_label), group in runs.groupby(["stage", "scenario", "n", "rater_sd_true", "assignment", "model", "model_label"], dropna=False):
        for cutoff in (10, 20, 30):
            raw = pd.to_numeric(group[f"raw_error_{cutoff}"], errors="coerce")
            adj = pd.to_numeric(group[f"adjusted_error_{cutoff}"], errors="coerce")
            delta = pd.to_numeric(group[f"delta_{cutoff}"], errors="coerce").dropna()
            valid = int(delta.count())
            mean_delta = float(delta.mean()) if valid else np.nan
            mcse = float(delta.std(ddof=1) / math.sqrt(valid)) if valid > 1 else np.nan
            rows.append({
                "stage": stage, "scenario": scenario, "n": int(n), "rater_sd_true": float(rater_sd), "assignment": assignment,
                "model": model, "model_label": model_label, "cutoff_pct": cutoff,
                "requested_reps": int(group["rep"].nunique()), "valid_reps": valid,
                "fit_failure_rate": float(group["fit_status"].isin(["exception", "nonconverged", "invalid_estimate", "invalid_random_effect", "incomplete_random_effects"]).mean()),
                "boundary_rate": float((group["fit_status"] == "boundary_zero").mean()),
                "raw_error_mean": float(raw.mean()) if raw.notna().any() else np.nan,
                "adjusted_error_mean": float(adj.mean()) if adj.notna().any() else np.nan,
                "delta_mean": mean_delta, "delta_sd": float(delta.std(ddof=1)) if valid > 1 else np.nan,
                "mcse_paired": mcse, "mc_low_95": mean_delta - 1.96 * mcse if valid > 1 else np.nan,
                "mc_high_95": mean_delta + 1.96 * mcse if valid > 1 else np.nan,
                "classification": "개선" if valid > 1 and mean_delta + 1.96 * mcse < 0 else "악화" if valid > 1 and mean_delta - 1.96 * mcse > 0 else "미확정" if valid > 1 else "산출 불가",
            })
    summary = pd.DataFrame(rows)
    summary.to_csv(RESULTS / "simulation_summary.csv", index=False, encoding="utf-8-sig")
    failure = runs.groupby(["stage", "scenario", "model", "fit_status"], dropna=False).size().rename("count").reset_index()
    failure.to_csv(RESULTS / "simulation_fit_status.csv", index=False, encoding="utf-8-sig")
    return runs, summary


def write_run_manifest(df: pd.DataFrame, args: argparse.Namespace) -> None:
    manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source_file": str(SOURCE), "source_sheet": SHEET, "source_rows": int(len(df)),
        "source_variables": list(df.columns), "python": sys.version,
        "numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__, "statsmodels": statsmodels.__version__,
        "reml": True, "optimizer_order": FIT_METHODS, "max_iter_per_attempt": MAX_ITER,
        "seeds": {"pilot": SEED_PILOT, "final": SEED_FINAL},
        "pilot_reps_per_condition": int(args.pilot_reps), "final_reps_per_condition": int(args.final_reps),
        "models": MODEL_SPECS, "rater_count": N_RATERS, "conditions": 12,
        "simulation_generator": {"mean": SCORE_MEAN, "performance_beta": PERF_BETA, "error_sd": ERROR_SD, "score_clip": [1, 5], "round_decimals": 2},
        "notes": [
            "performance_true는 수업자료에서 실제 관측 성과로 검증되지 않았으므로 실제 자료 모형의 결과변수/설명변수로 사용하지 않았다.",
            "가상자료에서만 생성 절차상 기준 성과로 사용하였다.",
            "경계 분산 0은 수렴 결과로 보존하고 보정량을 0으로 처리하였다.",
            "실패와 경계 적합을 분리하여 기록하였다.",
        ],
    }
    (RESULTS / "run_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2, default=json_safe), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="평가자 효과와 면담 우선순위 변화 분석")
    parser.add_argument("--stage", choices=["actual", "pilot", "final", "all"], default="actual")
    parser.add_argument("--pilot-reps", type=int, default=200)
    parser.add_argument("--final-reps", type=int, default=1000)
    args = parser.parse_args()
    RESULTS.mkdir(parents=True, exist_ok=True)
    df = load_data()
    data_desc, profile = describe_data(df)
    data_desc.to_csv(RESULTS / "data_descriptives.csv", index=False, encoding="utf-8-sig")
    profile.to_csv(RESULTS / "data_profile.csv", index=False, encoding="utf-8-sig")
    print(f"입력 자료 확인: N={len(df)}, 평가자={df['rater_id'].nunique()}, 변수={len(df.columns)}", flush=True)
    write_run_manifest(df, args)
    if args.stage in {"actual", "all"}:
        actual = run_actual(df)
        print("실제 자료 모형 요약:", flush=True)
        print(pd.DataFrame(actual["summary"])[["model_label", "status", "rater_sd", "icc", "turnover_20", "spearman_20"]].to_string(index=False), flush=True)
    if args.stage in {"pilot", "all"}:
        run_simulation(df, "pilot", args.pilot_reps, SEED_PILOT)
    if args.stage in {"final", "all"}:
        run_simulation(df, "final", args.final_reps, SEED_FINAL)
    if args.stage in {"pilot", "final", "all"}:
        runs, summary = summarize_simulation()
        if not summary.empty:
            print(f"시뮬레이션 집계 행: {len(summary)} / 반복 행: {len(runs)}", flush=True)


if __name__ == "__main__":
    main()
