#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
계획 연차를 '최초 설계(첫 연차에 적힌 총연구기간)'로 바꿔 기존 리포트를 한 번에 다시 만든다.
=====================================================================================

지금까지 리포트(report_chain, 3, 4, 5, mof)는 '마지막 연차의 계획(연장·단축 반영)'으로
계획 연차를 잡았다. 이 스크립트는 그 한 곳(ntis_chain.classify_status)만 최초 설계 기준으로 바꾼 뒤
기존 스크립트를 그대로 다시 돌린다. 다른 계산 방식은 하나도 바꾸지 않는다.

추가로 만드는 것 (report_recalc_extra.md)
  X1. 시작연도별 2연차+ 단절률을 부처 계열별·연구개발단계별로 (5편: '매끄럽게 떨어진 모양'이 어디서나 같은지)
  X2. 긴 과제의 낮은 완주율 분해: 기간이 길어서 쌓인 몫 vs 해마다 더 끊긴 몫 (6편)
  X3. 끊긴 해(달력 연도) 분포: 계획 연차별 연간 이탈률을 달력 연도로 (6편: 특정 해에 몰렸나)

실행 (ntis_chain*.py 와 같은 폴더, Anaconda Prompt)
  python ntis_recalc_init.py <데이터폴더>
  - 캐시(cache_proj.pkl, cache3_proj.pkl, cache_out.pkl)를 쓰므로 엑셀은 다시 읽지 않는다.
  - 과제명 유사도 계산이 두 번 있어서 전체 10~30분 걸릴 수 있다.

결과 (<데이터폴더>/_diag/ 안, 집계만 / 5건 미만은 '<5')
  report_chain_init.md, report_chain3_init.md, report_chain4_init.md,
  report_chain5_init.md, report_mof_init.md, report_recalc_extra.md
  기존 리포트(report_chain.md 등)는 건드리지 않는다(실행 전 백업 후 원래대로 되돌림).
  cache 파일은 공유하지 않는다. 공유해도 되는 것은 위 md 파일(집계)뿐이다.
"""

import os
import sys
import shutil
import time
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import ntis_diagnose as nd  # noqa: E402
import ntis_chain as ch     # noqa: E402

COHORT = (2013, 2020)
REPORTS = ["report_chain", "report_chain3", "report_chain4", "report_chain5", "report_mof"]


# ----------------------------------------------------------------------------
# 1. 계획 연차 정의만 최초 설계로 교체 (나머지는 원래 함수와 한 글자도 다르지 않음)
# ----------------------------------------------------------------------------
def classify_status_init(C, data_max):
    dur = (C["end_first"] - C["start"]).dt.days / 365.25          # 원래: end_last
    C["dur_y"] = dur
    C["exp_n"] = np.ceil((dur - 0.25).clip(lower=0.01)).astype("Int64")
    C["end_year"] = C["end_first"].dt.year.astype("Int64")        # 원래: end_last
    C["short"] = (C["exp_n"] - C["n_years"]).astype("Int64")
    st = pd.Series("판정 불가(날짜 결측)", index=C.index)
    ok = dur.notna()
    st[ok & (C["exp_n"] <= 1)] = "단년 과제"
    multi = ok & (C["exp_n"] >= 2)
    st[multi & C["left_cens"]] = "관측 불가(시작이 2007 이전)"
    st[multi & ~C["left_cens"] & (C["end_year"] >= data_max)] = "관측 불가(계획 종료가 데이터 끝 이후)"
    judge = multi & ~C["left_cens"] & (C["end_year"] < data_max)
    st[judge & (C["short"] <= 0)] = "완주"
    st[judge & (C["short"] == 1)] = "조기종료 후보(1연차 부족)"
    st[judge & (C["short"] >= 2)] = "조기종료 후보(2연차 이상 부족)"
    C["status"] = st
    C["judge"] = judge
    C["early"] = judge & (C["short"] >= 1)
    C["early2"] = judge & (C["short"] >= 2)
    return C


ch.classify_status = classify_status_init   # ntis_chain.main 과 다른 스크립트의 ch.classify_status 모두 이 함수를 쓰게 됨


def fmt_pct(x):
    return "-" if x is None or pd.isna(x) else f"{x * 100:.1f}%"


# ----------------------------------------------------------------------------
# 2. 기존 스크립트 다시 실행 (원래 리포트는 백업했다가 되돌림)
# ----------------------------------------------------------------------------
def run_all(folder):
    d = os.path.join(folder, "_diag")
    backup = {}
    for r in REPORTS:
        p = os.path.join(d, r + ".md")
        if os.path.exists(p):
            backup[r] = p + ".bak_final"
            shutil.copy2(p, backup[r])
    import ntis_chain3, ntis_chain4, ntis_chain5, ntis_mof   # noqa: E401
    steps = [("report_chain", ch.main), ("report_chain3", ntis_chain3.main),
             ("report_chain4", ntis_chain4.main), ("report_chain5", ntis_chain5.main),
             ("report_mof", ntis_mof.main)]
    try:
        for name, fn in steps:
            print(f"\n===== {name} (최초 설계 기준) =====", flush=True)
            sys.argv = [name, folder]
            fn()
            src = os.path.join(d, name + ".md")
            shutil.move(src, os.path.join(d, name + "_init.md"))
    finally:
        for r, b in backup.items():
            shutil.move(b, os.path.join(d, r + ".md"))   # 원래 리포트 복원


# ----------------------------------------------------------------------------
# 3. 추가 분석
# ----------------------------------------------------------------------------
def extra(folder):
    cp = os.path.join(folder, "_diag", "cache3_proj.pkl")
    P = pd.read_pickle(cp)
    P, C, _ = ch.build_chains(P)
    data_max = int(P["year"].max())
    C = classify_status_init(C, data_max)
    C["mgroup"] = C["ministry"].map(lambda m: ch.MINISTRY_GROUP.get(m, m) if isinstance(m, str) else "미상")

    out = ["# 재계산 추가 분석 (최초 설계 기준)\n",
           "_집계만 포함. 칸의 사슬 수가 100개 미만이면 '-'로 표시._\n"]

    # X1 ---------------------------------------------------------------
    J = C[C["judge"]].copy()
    out.append("\n## X1. 시작연도별 2연차+ 단절률 — 전체 / 부처 계열별 / 연구개발단계별\n")

    def by_year(df, key, keep):
        rows = []
        years = list(range(2007, 2021))
        for g in keep:
            dd = df[df[key] == g]
            r = {key: g}
            for y in years:
                s = dd[dd["first_year"] == y]["early2"]
                r[str(y)] = fmt_pct(s.mean()) if len(s) >= 100 else "-"
            rows.append(r)
        return nd.md_table(pd.DataFrame(rows))

    tot = {"구분": "전체"}
    for y in range(2007, 2021):
        s = J[J["first_year"] == y]["early2"]
        tot[str(y)] = fmt_pct(s.mean())
    out.append(nd.md_table(pd.DataFrame([tot])))
    big_m = J["mgroup"].value_counts()
    big_m = [m for m in big_m.index if big_m[m] >= 3000][:8]
    out.append("\n부처 계열별 (판정 사슬 3,000개 이상 계열):\n")
    out.append(by_year(J, "mgroup", big_m))
    big_s = [s for s in J["stage"].value_counts().index if isinstance(s, str)][:4]
    out.append("\n연구개발단계별:\n")
    out.append(by_year(J, "stage", big_s))
    out.append("\n_계열마다 2008→2015 무렵의 하락 모양이 비슷하면 '기록 방식이 자리 잡은 효과' 쪽, "
               "특정 계열만 떨어지면 그 계열의 변화 쪽에 무게가 실린다(원인 판정은 아님)._\n")

    # 공통 대상: 2013~2020 시작 판정 사슬
    K = J[J["first_year"].between(*COHORT)].copy()
    K["e"] = K["exp_n"].astype(int)
    K["ny"] = K["n_years"].astype(int)

    # 계획 연차별 완주율 / 연간 이탈률 (전체 계획 기준 완주)
    out.append("\n## X2. 계획 연차별 완주율과 연간 이탈률, 그리고 분해\n")
    groups = [(2, K["e"] == 2), (3, K["e"] == 3), (4, K["e"] == 4), (5, K["e"] == 5), (6, K["e"] >= 6)]
    rows, hz = [], {}
    for n, mask in groups:
        dd = K[mask]
        hs = []
        r = {"계획 연차": f"{n}연차" if n < 6 else "6연차 이상", "사슬 수": nd.mask_n(len(dd))}
        top = n if n < 6 else 6
        for k in range(2, top + 1):
            alive = (dd["ny"] >= k - 1).sum()
            drop = (dd["ny"] == k - 1).sum()
            h = drop / alive if alive else np.nan
            hs.append(h)
            r[f"{k - 1}→{k}"] = fmt_pct(h)
        hz[n] = float(np.nanmean(hs)) if hs else np.nan
        r["평균 연간 이탈률"] = fmt_pct(hz[n])
        r["완주율(계획 전체)"] = fmt_pct((dd["ny"] >= dd["e"]).mean())
        r["6연차까지 이어짐"] = fmt_pct((dd["ny"] >= 6).mean()) if n == 6 else ""
        r["2연차+ 단절"] = fmt_pct(((dd["e"] - dd["ny"]) >= 2).mean())
        rows.append(r)
    cols = ["계획 연차", "사슬 수"] + [f"{k-1}→{k}" for k in range(2, 7)] + \
           ["평균 연간 이탈률", "완주율(계획 전체)", "6연차까지 이어짐", "2연차+ 단절"]
    out.append(nd.md_table(pd.DataFrame(rows).reindex(columns=cols).fillna("")))

    # 분해: 3연차 과제의 평균 연간 이탈률이 그대로 이어졌다면 n연차 과제의 완주율은?
    out.append("\n분해 — '3연차 과제의 평균 연간 이탈률'로 n연차를 버텼다면:\n")
    h3 = hz[3]
    c3 = ((K[K["e"] == 3]["ny"]) >= 3).mean()
    rows = []
    for n, mask in groups[2:]:
        dd = K[mask]
        steps = (n - 1) if n < 6 else (dd["e"] - 1)
        c_act = (dd["ny"] >= dd["e"]).mean()
        c_if = (1 - h3) ** steps if n < 6 else float(((1 - h3) ** steps).mean())
        gap = c3 - c_act
        share = (c3 - c_if) / gap if gap > 0 else np.nan
        if pd.notna(share) and not (0 <= share <= 1):
            share = np.nan      # 격차가 너무 작거나 방향이 반대면 분해가 의미 없음
        rows.append({"계획 연차": f"{n}연차" if n < 6 else "6연차 이상",
                     "3연차 완주율": fmt_pct(c3), "실제 완주율": fmt_pct(c_act),
                     "3연차 이탈률로 버텼다면": fmt_pct(c_if),
                     "격차 중 '기간이 길어서' 몫": fmt_pct(share),
                     "격차 중 '해마다 더 끊겨서' 몫": fmt_pct(1 - share) if pd.notna(share) else "-"})
    out.append(nd.md_table(pd.DataFrame(rows)))
    out.append(f"\n_3연차 과제 평균 연간 이탈률 = {fmt_pct(h3)}. 6연차 이상은 사슬마다 자기 계획 연차로 계산해 평균._\n")

    # X3 ---------------------------------------------------------------
    out.append("\n## X3. 달력 연도별 이탈률 — 계획 연차 구간별\n")
    out.append("'그해 기록이 있고, 계획상 그 뒤로 2년 이상 남은 사슬' 중 다음 해 기록이 없는 비율 "
               "(마지막 1년 누락 잡음을 줄이려고 계획이 2년 이상 남은 경우만 셈).\n")
    K["plan_last"] = K["first_year"] + K["e"] - 1
    K["bin"] = pd.cut(K["e"], [1, 3, 5, 100], labels=["2~3연차", "4~5연차", "6연차 이상"])
    yrs = P[P["root"].isin(K.index)].groupby("root")["year"].apply(set)
    rows = []
    for y in range(COHORT[0], 2022):
        r = {"연도": y}
        for b in ["2~3연차", "4~5연차", "6연차 이상"]:
            dd = K[(K["bin"] == b) & (K["first_year"] <= y) & (K["plan_last"] >= y + 2)]
            ys = yrs.reindex(dd.index)
            act = ys.map(lambda s: y in s if isinstance(s, set) else False)
            dd = dd[act.values]
            ys = ys[act.values]
            nxt = ys.map(lambda s: (y + 1) in s)
            n = len(dd)
            r[f"{b} 대상"] = nd.mask_n(n)
            r[f"{b} 이탈률"] = fmt_pct(1 - nxt.mean()) if n >= 100 else "-"
        rows.append(r)
    out.append(nd.md_table(pd.DataFrame(rows)))
    out.append("\n_특정 연도에 모든 구간이 함께 튀면 그해의 외부 사정, 긴 과제만 꾸준히 높으면 구조적 차이 쪽에 "
               "무게가 실린다(원인 판정은 아님)._\n")

    path = os.path.join(folder, "_diag", "report_recalc_extra.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(f"\n추가 분석 저장: {path}")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        sys.exit(1)
    folder = args[0]
    t0 = time.time()
    run_all(folder)
    extra(folder)
    print(f"\n전체 완료 ({int(time.time() - t0)}초). 결과: _diag 폴더의 *_init.md 5개와 report_recalc_extra.md")


if __name__ == "__main__":
    main()
