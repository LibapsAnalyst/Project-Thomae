#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
NTIS 과제 사슬 분석 — 4차 (마무리 점검 두 가지)
================================================
  I. 긴 과제는 '몇 연차에서' 끊기는가
     계획 연차별로, 사슬이 k연차까지 이어진 비율(생존 곡선)과
     일찍 끝난 사슬이 실제로 몇 연차에서 멈췄는지 분포를 본다.
  J. 해수부 이상치는 어디서 오는가
     해수부 안에서 사업별로 조기종료(2연차+)를 쪼개, 일부 사업에 몰려 있는지 본다.
     사업명은 리포트에 쓰지 않고 '사업 A, B...'로만 표시한다.

사용법 (다른 스크립트와 같은 폴더, ntis_chain3.py 를 한 번 돌려서 cache3_proj.pkl 이 있어야 함)
  python ntis_chain4.py <데이터폴더>
  -> <데이터폴더>/_diag/report_chain4.md
"""

import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ntis_diagnose as nd   # noqa: E402
import ntis_chain as ch      # noqa: E402

COHORT = (2013, 2020)
SMALL = nd.SMALL_CELL


def fmt_pct(x):
    return "-" if pd.isna(x) else f"{x * 100:.1f}%"


def main():
    import warnings
    warnings.filterwarnings("ignore")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        sys.exit(1)
    folder = args[0]
    cp = os.path.join(folder, "_diag", "cache3_proj.pkl")
    if not os.path.exists(cp):
        print("cache3_proj.pkl 이 없습니다. ntis_chain3.py 를 먼저 실행하세요.")
        sys.exit(1)
    t0 = time.time()
    P = pd.read_pickle(cp)
    print("사슬 만드는 중...")
    P, C, _ = ch.build_chains(P)
    C = ch.classify_status(C, int(P["year"].max()))
    first = P.sort_values(["year", "start"]).drop_duplicates("root", keep="first").set_index("root")
    C["biz"] = first["biz"].astype("string")
    C["mgroup"] = C["ministry"].map(lambda m: ch.MINISTRY_GROUP.get(m, m) if isinstance(m, str) else "미상")
    K = C[C["judge"] & C["first_year"].between(*COHORT)].copy()
    K["exp_n"] = K["exp_n"].astype(int)
    K["n_years"] = K["n_years"].astype(int)

    out = ["# NTIS 과제 사슬 분석 리포트 (4차: 마무리 점검)\n",
           f"_대상: {COHORT[0]}~{COHORT[1]}년 시작, 판정 가능한 다년도 사슬 {len(K):,}개. "
           f"집계만 포함, {SMALL}건 미만은 '<{SMALL}'. 사업명은 표시하지 않음._\n"]

    # ---------------- I. 몇 연차에서 끊기나
    out.append("## I1. 계획 연차별 생존 곡선 (k연차까지 이어진 사슬 비율)\n")
    rows = []
    for n in (3, 4, 5, 6):
        d = K[K["exp_n"] == n] if n < 6 else K[K["exp_n"] >= 6]
        if len(d) < 100:
            continue
        r = {"계획 연차": f"{n}연차" if n < 6 else "6연차 이상", "사슬 수": f"{len(d):,}"}
        for k in range(1, 7):
            if n < 6 and k > n:
                r[f"{k}연차"] = ""
            else:
                r[f"{k}연차"] = fmt_pct((d["n_years"] >= k).mean())
        rows.append(r)
    out.append(nd.md_table(pd.DataFrame(rows)))
    out.append("\n_각 칸은 '그 연차까지 기록이 이어진 사슬' 비율. 앞 칸보다 크게 떨어지는 지점이 끊김이 몰리는 연차다._\n")

    out.append("\n## I2. 일찍 끝난 사슬은 몇 연차에서 멈췄나 (조기종료 1연차+ 사슬만)\n")
    E = K[K["early"]]
    rows = []
    for n in (3, 4, 5, 6):
        d = E[E["exp_n"] == n] if n < 6 else E[E["exp_n"] >= 6]
        if len(d) < 30:
            continue
        v = d["n_years"].clip(upper=6).value_counts().sort_index()
        r = {"계획 연차": f"{n}연차" if n < 6 else "6연차 이상", "조기종료 사슬": f"{len(d):,}"}
        for k in range(1, 6):
            r[f"{k}연차에서 멈춤"] = fmt_pct(v.get(k, 0) / len(d)) if (n >= 6 or k < n) else ""
        rows.append(r)
    out.append(nd.md_table(pd.DataFrame(rows)))
    out.append("\n_특정 연차에 몰려 있으면 그 시점에 계속 여부를 정하는 절차(예: 단계 구분)가 있을 가능성을 시사한다. "
               "이 데이터에는 단계 구분 정보가 없어 직접 확인할 수는 없다._\n")

    # 계획 종료일 변경과 함께 보기: 마지막 연차에서 종료일을 앞당긴(단축) 경우
    out.append("\n참고: 조기종료 사슬 중 마지막 연차 기록에서 계획 종료일 자체가 앞당겨진(협약 단축으로 보이는) 비율: "
               f"{fmt_pct(((E['end_last'] - E['end_first']).dt.days < -31).mean()) if len(E) else '-'}\n")

    # ---------------- J. 해수부
    out.append("\n## J. 해수부 이상치 점검 (조기종료 2연차+ 기준)\n")
    H = K[K["mgroup"] == "해수부"]
    if len(H) < 50:
        out.append("해수부 사슬이 너무 적어 점검하지 않습니다.\n")
    else:
        out.append(f"- 해수부 사슬 {len(H):,}개, 조기종료(2+) {fmt_pct(H['early2'].mean())} "
                   f"(해수부 제외 전체 {fmt_pct(K.loc[K['mgroup'] != '해수부', 'early2'].mean())})\n")
        g = H.groupby("biz").agg(n=("early2", "size"), e=("early2", "sum")).sort_values("e", ascending=False)
        tot_e = int(g["e"].sum())
        out.append(f"- 해수부 사업 수: {len(g):,}개, 조기종료(2+) 사슬 {tot_e:,}개\n")
        if tot_e:
            out.append(f"- 상위 1개 사업이 차지하는 비율: {fmt_pct(g['e'].iloc[0] / tot_e)}, "
                       f"상위 3개: {fmt_pct(g['e'].head(3).sum() / tot_e)}, 상위 5개: {fmt_pct(g['e'].head(5).sum() / tot_e)}\n")
            labels = [f"사업 {chr(65 + i)}" for i in range(min(8, len(g)))]
            top = g.head(8)
            out.append("\n조기종료가 많은 순 상위 사업 (이름 비공개):\n")
            out.append(nd.md_table(pd.DataFrame({
                "사업": labels, "사슬 수": [nd.mask_n(x) for x in top["n"]],
                "조기종료(2+) 사슬": [nd.mask_n(x) for x in top["e"]],
                "사업 내 조기종료율": [fmt_pct(e / n) if n >= SMALL else "-" for e, n in zip(top["e"], top["n"])],
                "해수부 조기종료 중 비중": [fmt_pct(e / tot_e) for e in top["e"]]})))
            rest = H[~H["biz"].isin(g.index[:3])]
            out.append(f"\n- 상위 3개 사업을 뺀 해수부 조기종료(2+): {fmt_pct(rest['early2'].mean())} ({len(rest):,}개 사슬)\n")

        out.append("\n해수부 시작연도별:\n")
        y = H.groupby("first_year").agg(n=("early2", "size"), e=("early2", "mean"))
        out.append(nd.md_table(pd.DataFrame({"시작연도": y.index.astype(int), "사슬 수": [nd.mask_n(x) for x in y["n"]],
                                             "조기종료(2+)": [fmt_pct(x) for x in y["e"]]})))
        out.append("\n해수부 계획 연차별:\n")
        H2 = H.assign(b=pd.cut(H["exp_n"], [1, 2, 3, 5, 100], labels=["2연차", "3연차", "4~5연차", "6연차 이상"]))
        o2 = K.assign(b=pd.cut(K["exp_n"], [1, 2, 3, 5, 100], labels=["2연차", "3연차", "4~5연차", "6연차 이상"]))
        a = H2.groupby("b", observed=True).agg(n=("early2", "size"), e=("early2", "mean"))
        b = o2[o2["mgroup"] != "해수부"].groupby("b", observed=True)["early2"].mean()
        out.append(nd.md_table(pd.DataFrame({"계획 연차": a.index.astype(str), "해수부 사슬": [nd.mask_n(x) for x in a["n"]],
                                             "해수부 조기종료(2+)": [fmt_pct(x) for x in a["e"]],
                                             "다른 부처 조기종료(2+)": [fmt_pct(b.get(i)) for i in a.index]})))

        # 비교용: 다른 큰 부처들의 '상위 3개 사업 집중도'
        out.append("\n비교: 부처별 조기종료(2+)의 상위 3개 사업 집중도\n")
        rows = []
        for mg, d in K.groupby("mgroup"):
            gg = d.groupby("biz")["early2"].sum().sort_values(ascending=False)
            if gg.sum() < 30:
                continue
            rows.append({"부처 계열": mg, "조기종료(2+) 사슬": f"{int(gg.sum()):,}", "사업 수": f"{d['biz'].nunique():,}",
                         "상위 3개 사업 비중": fmt_pct(gg.head(3).sum() / gg.sum())})
        out.append(nd.md_table(pd.DataFrame(rows).sort_values("부처 계열")))

    path = os.path.join(folder, "_diag", "report_chain4.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(f"완료 ({int(time.time() - t0)}초): {path}")


if __name__ == "__main__":
    main()
