#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
NTIS 과제 사슬 분석 — 5차 (민감도 분석)
========================================
"정의를 바꿔도 결론이 유지되는가"를 확인한다. 기준값을 하나씩만 바꿔 핵심 숫자 3개가 얼마나 움직이는지 본다.

  핵심 숫자
    ① 조기종료율 (번호 교체 제외)
    ② 완주 vs 조기종료의 억원당 사업화·논문 (같은 부처 계열 × 계획 연차 칸 안 비교)
    ③ 해수부 조기종료율 / 다른 부처 조기종료율 (배율)
  바꿔 보는 기준
    - 조기종료 기준: 2연차+ (기본) / 1연차+
    - 분석 기간(시작연도): 2013~2020 (기본) / 2015~2020 / 2010~2020
    - 기대 연차 계산식: ceil(기간-0.25) (기본) / round(기간) / ceil(기간-0.1)
    - 번호 교체 판단 과제명 유사도: 0.5 (기본) / 0.4 / 0.6 / 보정 안 함
  추가
    K2. 계획 연차별 '연간 이탈률' — 계획이 길수록 완주율이 낮은 것이
        해마다 끊기는 확률이 높아서인지, 기간이 길어 누적돼서인지 구분한다.

사용법 (다른 스크립트와 같은 폴더, cache3_proj.pkl · cache_out.pkl 필요)
  python ntis_chain5.py <데이터폴더>
  -> <데이터폴더>/_diag/report_chain5.md
"""

import os
import sys
import time
from collections import defaultdict

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ntis_diagnose as nd    # noqa: E402
import ntis_chain as ch       # noqa: E402
import ntis_chain3 as ch3     # noqa: E402

OUT = ["논문", "사업화"]


def fmt_pct(x):
    return "-" if pd.isna(x) else f"{x * 100:.1f}%"


def exp_n(dur, kind):
    d = dur.clip(lower=0.01)
    if kind == "ceil25":
        v = np.ceil(d - 0.25)
    elif kind == "round":
        v = np.floor(d + 0.5)
    else:  # ceil10
        v = np.ceil(d - 0.1)
    return v.clip(lower=1)


def best_similarity(C, roots, cap=300):
    """같은 기관·사업에서 마지막 해/다음 해에 시작한 다른 사슬과의 최대 과제명 유사도"""
    idx = defaultdict(list)
    ok = C["org"].notna() & C["biz"].notna()
    for r, o, b, y in zip(C.index[ok], C.loc[ok, "org"], C.loc[ok, "biz"], C.loc[ok, "first_year"]):
        idx[(o, b, int(y))].append(r)
    gram = {}

    def g(r):
        if r not in gram:
            gram[r] = ch3.bigrams(C.at[r, "title_first"])
        return gram[r]

    out = {}
    for r in roots:
        o, b, L = C.at[r, "org"], C.at[r, "biz"], int(C.at[r, "last_year"])
        if pd.isna(o) or pd.isna(b):
            out[r] = np.nan
            continue
        cands = [c for y in (L, L + 1) for c in idx.get((o, b, y), []) if c != r][:cap]
        tr = ch3.bigrams(C.at[r, "title_last"])
        out[r] = max((ch3.jacc(tr, g(c)) for c in cands), default=0.0)
    return pd.Series(out, dtype=float)


def evaluate(C, cnt, sim, exp_kind="ceil25", cohort=(2013, 2020), short_min=2, sim_t=0.5):
    data_max = int(C["last_year"].max())
    e = exp_n(C["dur_y"], exp_kind)
    short = e - C["n_years"]
    judge = C["dur_y"].notna() & (e >= 2) & ~C["left_cens"] & (C["end_year"] < data_max) \
        & C["first_year"].between(*cohort)
    K = C[judge].copy()
    K["e"] = e[judge]
    K["early"] = short[judge] >= short_min
    if sim_t is not None:
        s = sim.reindex(K.index)
        K["early"] = K["early"] & ~(s >= sim_t).fillna(False)
    res = {"n": len(K), "rate": K["early"].mean()}
    # 해수부 배율
    mof = K["mgroup"] == "해수부"
    a, b = K.loc[mof, "early"].mean(), K.loc[~mof, "early"].mean()
    res["mof"] = a / b if b and b > 0 else np.nan
    # 성과 비교: 마지막 연차 2020 이전, 칸 = 부처 계열 × 계획 연차 구간
    W = K[K["last_year"] <= 2020].copy()
    for t in OUT:
        W[t] = cnt[t].reindex(W.index).fillna(0).to_numpy()
    W["eb"] = pd.cut(W["e"], [1, 2, 3, 5, 100], labels=["2", "3", "4-5", "6+"])
    W["grp"] = np.where(W["early"], "E", "F")
    # 1연차 부족(기준 미달)인 사슬은 완주로도 조기종료로도 보지 않는다: 계획 연차 이상만 완주
    full = (W["n_years"] >= W["e"])
    W = W[W["early"] | full]
    for t in OUT:
        F, E = W[W["grp"] == "F"], W[W["grp"] == "E"]
        fe, ee = F["fund"].sum() / 1e8, E["fund"].sum() / 1e8
        res[f"{t}_F"] = F[t].sum() / fe if fe > 0 else np.nan
        res[f"{t}_E"] = E[t].sum() / ee if ee > 0 else np.nan
    diffs, w = {t: [] for t in OUT}, []
    for _, d in W.groupby(["mgroup", "eb"], observed=True):
        F, E = d[d["grp"] == "F"], d[d["grp"] == "E"]
        if len(F) < 30 or len(E) < 30:
            continue
        fe, ee = F["fund"].sum() / 1e8, E["fund"].sum() / 1e8
        if fe <= 0 or ee <= 0:
            continue
        w.append(len(E))
        for t in OUT:
            diffs[t].append(F[t].sum() / fe - E[t].sum() / ee)
    w = np.array(w, float)
    for t in OUT:
        res[f"{t}_diff"] = float(np.sum(np.array(diffs[t]) * w) / w.sum()) if len(w) else np.nan
    res["cells"] = len(w)
    return res


def main():
    import warnings
    warnings.filterwarnings("ignore")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        sys.exit(1)
    folder = args[0]
    d = os.path.join(folder, "_diag")
    cp, co = os.path.join(d, "cache3_proj.pkl"), os.path.join(d, "cache_out.pkl")
    if not (os.path.exists(cp) and os.path.exists(co)):
        print("cache3_proj.pkl / cache_out.pkl 이 없습니다. ntis_chain3.py 를 먼저 실행하세요.")
        sys.exit(1)
    t0 = time.time()
    P, O = pd.read_pickle(cp), pd.read_pickle(co)
    print("사슬 만드는 중...")
    P, C, _ = ch.build_chains(P)
    C = ch.classify_status(C, int(P["year"].max()))
    first = P.sort_values(["year", "start"]).drop_duplicates("root", keep="first").set_index("root")
    last = P.sort_values(["year", "end"]).drop_duplicates("root", keep="last").set_index("root")
    C["org"] = first["org"].astype("string")
    C["biz"] = first["biz"].astype("string")
    C["title_first"], C["title_last"] = first["title"], last["title"]
    C["mgroup"] = C["ministry"].map(lambda m: ch.MINISTRY_GROUP.get(m, m) if isinstance(m, str) else "미상")

    O = O[O["id"].isin(P["id"])].copy()
    O["root"] = O["id"].map(dict(zip(P["id"], P["root"])))
    O["type"] = O["type"].astype(str)
    cnt = O.groupby(["root", "type"]).size().unstack(fill_value=0)
    cnt.columns = [str(c) for c in cnt.columns]
    cnt = cnt.reindex(columns=OUT, fill_value=0)

    # 유사도는 가장 넓은 정의(1연차+, 2010~2020, 모든 계산식)의 조기종료 후보에 대해 한 번만 계산
    data_max = int(C["last_year"].max())
    cand = pd.Series(False, index=C.index)
    for k in ("ceil25", "round", "ceil10"):
        e = exp_n(C["dur_y"], k)
        cand |= C["dur_y"].notna() & (e >= 2) & ~C["left_cens"] & (C["end_year"] < data_max) \
            & C["first_year"].between(2010, 2020) & ((e - C["n_years"]) >= 1)
    print(f"과제명 유사도 계산 중 ({int(cand.sum()):,}개 사슬, 몇 분 걸릴 수 있음)...")
    sim = best_similarity(C, C.index[cand].tolist())

    variants = [
        ("기본값", {}),
        ("조기종료 기준 1연차+", {"short_min": 1}),
        ("분석 기간 2015~2020", {"cohort": (2015, 2020)}),
        ("분석 기간 2010~2020", {"cohort": (2010, 2020)}),
        ("기대 연차 round(기간)", {"exp_kind": "round"}),
        ("기대 연차 ceil(기간-0.1)", {"exp_kind": "ceil10"}),
        ("유사도 기준 0.4", {"sim_t": 0.4}),
        ("유사도 기준 0.6", {"sim_t": 0.6}),
        ("번호 교체 보정 안 함", {"sim_t": None}),
    ]
    rows = []
    for name, kw in variants:
        print(f"  - {name}")
        r = evaluate(C, cnt, sim, **kw)
        rows.append({"바꾼 기준": name, "대상 사슬": f"{r['n']:,}", "① 조기종료율": fmt_pct(r["rate"]),
                     "② 사업화/억원 완주": f"{r['사업화_F']:.3f}", "② 사업화/억원 조기종료": f"{r['사업화_E']:.3f}",
                     "② 사업화/억원 칸 안 차이": f"{r['사업화_diff']:+.3f}",
                     "② 논문/억원 칸 안 차이": f"{r['논문_diff']:+.3f}",
                     "③ 해수부 배율": f"{r['mof']:.1f}배" if pd.notna(r["mof"]) else "-",
                     "비교 칸 수": r["cells"]})

    out = ["# NTIS 과제 사슬 분석 리포트 (5차: 민감도 분석)\n",
           "_집계만 포함. 기본값: 조기종료 2연차+, 2013~2020년 시작, 기대 연차 = ceil(기간-0.25), "
           "과제명 유사도 0.5 이상이면 번호 교체로 보고 제외. 표의 각 줄은 기본값에서 기준 하나만 바꾼 결과._\n",
           "## K1. 기준을 바꿔도 결론이 유지되는가\n",
           nd.md_table(pd.DataFrame(rows)),
           "\n_② 칸 안 차이 = 같은 부처 계열 × 계획 연차 칸 안에서 (완주 − 조기종료)의 억원당 건수 차이를 "
           "조기종료 사슬 수로 가중평균한 값. 완주는 계획 연차를 다 채운 사슬만, 기준 미달 부족(1연차 부족 등)은 비교에서 제외._\n"]

    # K2. 연간 이탈률
    out.append("\n## K2. 계획 연차별 연간 이탈률 (기본값 대상)\n")
    e = exp_n(C["dur_y"], "ceil25")
    judge = C["dur_y"].notna() & (e >= 2) & ~C["left_cens"] & (C["end_year"] < data_max) \
        & C["first_year"].between(2013, 2020)
    K = C[judge].assign(e=e[judge].astype(int))
    rows = []
    for n in (2, 3, 4, 5, 6):
        dd = K[K["e"] == n] if n < 6 else K[K["e"] >= 6]
        if len(dd) < 100:
            continue
        r = {"계획 연차": f"{n}연차" if n < 6 else "6연차 이상", "사슬 수": f"{len(dd):,}"}
        hs = []
        for k in range(2, 7):
            if n < 6 and k > n:
                r[f"{k - 1}→{k}연차"] = ""
                continue
            alive_prev = (dd["n_years"] >= k - 1).sum()
            drop = ((dd["n_years"] == k - 1)).sum()
            h = drop / alive_prev if alive_prev else np.nan
            hs.append(h)
            r[f"{k - 1}→{k}연차"] = fmt_pct(h)
        r["평균 연간 이탈률"] = fmt_pct(np.nanmean(hs)) if hs else "-"
        r["완주율"] = fmt_pct((dd["n_years"] >= np.minimum(dd["e"], 6)).mean())
        rows.append(r)
    out.append(nd.md_table(pd.DataFrame(rows)))
    out.append("\n_각 칸 = 그 연차까지 이어진 사슬 중 다음 연차로 이어지지 못한 비율. "
               "평균 연간 이탈률이 계획 연차와 상관없이 비슷하면, 긴 과제의 낮은 완주율은 대부분 기간이 길어 누적된 결과다. "
               "마지막 칸은 '마지막 1년 누락'(입력 방식 잡음)이 섞여 높게 나올 수 있다._\n")
    out.append("\n_번호 교체 보정은 K1에만 적용했고 K2는 보정 전 사슬 기준이다._\n")

    path = os.path.join(d, "report_chain5.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(f"완료 ({int(time.time() - t0)}초): {path}")


if __name__ == "__main__":
    main()
