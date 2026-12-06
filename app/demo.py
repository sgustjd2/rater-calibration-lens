"""가상 데모 데이터. 기말 시뮬레이션 생성식(평균 4.08, β 0.4, 오차 SD 0.3, 1~5 clip, 소수 2자리)을 따른다.
잠재 성과는 생성에만 쓰고 출력하지 않는다. 수업 원자료와 무관한 가상 인물이다."""
import numpy as np
import pandas as pd

N_RATERS = 25
SCORE_MEAN, PERF_BETA, ERROR_SD = 4.08, 0.40, 0.30
DEPARTMENTS = ["영업", "운영", "IT", "재무", "마케팅", "연구개발", "고객지원", "인사"]
LEVELS = ["사원", "선임", "책임", "수석", "팀장"]
LEVEL_P = [0.30, 0.30, 0.22, 0.12, 0.06]
SURNAMES = list("김이박최정강조윤장임한오서신권황안송류홍")
GIVEN = list("민서지현수영준우진하은도윤아성재경태희연주호")


def _names(rng: np.random.Generator, k: int) -> list[str]:
    """가상 한국어 이름 k개 (중복 없음)."""
    out: dict[str, None] = {}  # dict = 삽입 순서 보존 → 시드가 같으면 이름도 같음 (set은 실행마다 순서가 바뀜)
    while len(out) < k:
        out[rng.choice(SURNAMES) + rng.choice(GIVEN) + rng.choice(GIVEN)] = None
    return list(out)


def generate(n: int = 500, rater_sd: float = 0.2, seed: int = 20261119) -> tuple[pd.DataFrame, dict[str, float]]:
    """(데이터, 실제 평가자 효과) 반환. n은 25의 배수."""
    if n % N_RATERS:
        raise ValueError(f"n은 {N_RATERS}의 배수여야 합니다")
    rng = np.random.default_rng(seed)
    raters = [f"R{i:02d}" for i in range(1, N_RATERS + 1)]
    effects = dict(zip(raters, rng.normal(0, rater_sd, N_RATERS)))
    level_idx = rng.choice(len(LEVELS), n, p=LEVEL_P)
    tenure = np.round(np.clip(rng.gamma(2.0, 1.2, n) + level_idx * 1.6, 0.2, 25), 1)
    rater_ids = rng.permutation(np.repeat(raters, n // N_RATERS))
    perf_z = rng.normal(0, 1, n)
    score = SCORE_MEAN + PERF_BETA * perf_z + np.array([effects[r] for r in rater_ids]) + rng.normal(0, ERROR_SD, n)
    df = pd.DataFrame({
        "employee_id": [f"E{i:04d}" for i in range(1, n + 1)],
        "rater_id": rater_ids,
        "department": rng.choice(DEPARTMENTS, n),
        "job_level": [LEVELS[i] for i in level_idx],
        "tenure_years": tenure,
        "goal_difficulty": np.round(np.clip(rng.normal(2.91, 0.61, n), 1, 5), 2),
        "rating_score": np.round(np.clip(score, 1, 5), 2),
    })
    # 이름은 별도 난수열로 만들어 기존 점수 생성 결과를 바꾸지 않는다
    nrng = np.random.default_rng(seed + 1)
    rater_name = dict(zip(raters, _names(nrng, N_RATERS)))
    df["employee_name"] = _names(nrng, n)
    df["rater_name"] = df["rater_id"].map(rater_name)
    # 직전 성과 지표(배정 진단용): 현재 평가자와 무관, 별도 난수열이라 기존 점수는 그대로
    prng = np.random.default_rng(seed + 2)
    df["prior_score"] = np.round(np.clip(SCORE_MEAN + PERF_BETA * perf_z + prng.normal(0, ERROR_SD, n), 1, 5), 2)
    return df, {k: float(v) for k, v in effects.items()}
