#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
해수부 조기종료율 원인 추측 확인 (5편 해수부 점검에 M2 사용)
==============================================================
  M1. 끊긴 '해'가 특정 연도에 몰리는가
      달력 연도별로 '그해까지 이어졌고 계획상 다음 해도 있어야 하는 사슬' 중
      그해를 마지막으로 끊긴 비율(연도별 이탈률)을 해수부와 다른 부처로 나란히 본다.
      특정 연도에 해수부만 튀면 그 시점의 시스템·관리 체계 변화를 의심할 수 있다.
  M2. 다른 사업으로 옮겨간 후속 과제가 있는가
      끊긴 사슬의 마지막 해 또는 다음 해에, 같은 수행기관에서 시작한 과제명이 비슷한(0.5+) 새 사슬을
      (a) 같은 사업 안에서만 / (b) 사업 무관하게 찾고, 완주 사슬(비교군)과 비교한다.
      (b)에서 해수부만 크게 오르면 사업 개편으로 번호가 바뀐 경우가 많다는 뜻이다.

사용법 (다른 스크립트와 같은 폴더, cache3_proj.pkl 필요)
  python ntis_mof.py <데이터폴더>
  -> <데이터폴더>/_diag/report_mof.md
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

COHORT = (2013, 2020)
MOF = "해수부"


def fmt_pct(x):
    return "-" if pd.isna(x) else f"{x * 100:.1f}%"


def successor_share(C, roots, same_biz, cap=3000, t=0.5):
    """roots 중, 같은 기관(+같은 사업) 마지막 해/다음 해 시작 사슬 가운데 과제명 유사도 t 이상이 있는 비율"""
    idx = defaultdict(list)
    ok = C["org"].notna()
    for r, o, b, y in zip(C.index[ok], C.loc[ok, "org"], C.loc[ok, "biz"], C.loc[ok, "first_year"]):
        idx[(o, b if same_biz else None, int(y))].append(r)
    gram = {}

    def g(r):
        if r not in gram:
            gram[r] = ch3.bigrams(C.at[r, "title_first"])
        return gram[r]

    hit, n = 0, 0
    for r in roots:
        o, b, L = C.at[r, "org"], C.at[r, "biz"], int(C.at[r, "last_year"])
        if pd.isna(o) or (same_biz and pd.isna(b)):
            continue
        n += 1
        key_b = b if same_biz else None
        cands = [c for y in (L, L + 1) for c in idx.get((o, key_b, y), []) if c != r][:cap]
        tr = ch3.bigrams(C.at[r, "title_last"])
        if any(ch3.jacc(tr, g(c)) >= t for c in cands):
            hit += 1
    return hit / n if n else np.nan, n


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
    last = P.sort_values(["year", "end"]).drop_duplicates("root", keep="last").set_index("root")
    C["org"] = first["org"].astype("string")
    C["biz"] = first["biz"].astype("string")
    C["title_first"], C["title_last"] = first["title"], last["title"]
    C["mgroup"] = C["ministry"].map(lambda m: ch.MINISTRY_GROUP.get(m, m) if isinstance(m, str) else "미상")
    K = C[C["judge"] & C["first_year"].between(*COHORT)].copy()
    K["is_mof"] = K["mgroup"] == MOF
    K["exp_n"] = K["exp_n"].astype(int)
    K["n_years"] = K["n_years"].astype(int)
    K["plan_last"] = K["first_year"] + K["exp_n"] - 1   # 계획상 마지막 연차의 해

    out = ["# 해수부 조기종료율 원인 확인\n",
           f"_대상: {COHORT[0]}~{COHORT[1]}년 시작, 판정 가능한 다년도 사슬. 집계만 포함._\n",
           f"- 해수부 사슬 {int(K['is_mof'].sum()):,}개, 다른 부처 {int((~K['is_mof']).sum()):,}개\n"]

    # ---------------- M1. 달력 연도별 이탈률
    out.append("\n## M1. 달력 연도별 이탈률: 그해를 마지막으로 끊긴 비율\n")
    out.append("'그해 기록이 있고, 계획상 다음 해 기록도 있어야 하는 사슬' 중 다음 해 기록이 없는 비율. "
               "(마지막 1년 누락 잡음을 줄이려고 계획상 마지막 해 바로 전 해는 제외하고, '다음 해 이후 계획이 2년 이상 남은' 경우만 셈)\n")
    rows = []
    yrs = range(COHORT[0], int(K["last_year"].max()) + 1)
    for y in yrs:
        r = {"연도": y}
        for lab, d in (("해수부", K[K["is_mof"]]), ("다른 부처", K[~K["is_mof"]])):
            # 그해 기록이 있는 사슬: first_year <= y <= last_year (공백 거의 없음)
            at = d[(d["first_year"] <= y) & (d["last_year"] >= y) & (d["plan_last"] >= y + 2)]
            drop = (at["last_year"] == y).sum()
            r[f"{lab} 대상"] = nd.mask_n(len(at))
            r[f"{lab} 이탈률"] = fmt_pct(drop / len(at)) if len(at) >= 20 else "-"
        rows.append(r)
    out.append(nd.md_table(pd.DataFrame(rows)))

    out.append("\n해수부 조기종료(2연차+) 사슬이 끊긴 해(마지막 연차) 분포:\n")
    E = K[K["is_mof"] & K["early2"]]
    v = E["last_year"].value_counts().sort_index()
    out.append(nd.md_table(pd.DataFrame({"마지막 연차": v.index.astype(int), "사슬 수": [nd.mask_n(x) for x in v.values],
                                         "비중": [fmt_pct(x / len(E)) for x in v.values]})))

    # ---------------- M2. 다른 사업으로 옮겨간 후속 과제
    print("후속 과제 찾는 중 (몇 분 걸릴 수 있음)...")
    out.append("\n## M2. 끊긴 뒤 같은 기관에서 과제명이 비슷한 새 과제가 시작됐나\n")
    rng = np.random.default_rng(0)

    def sample(idx, k):
        idx = list(idx)
        return list(rng.choice(idx, size=min(k, len(idx)), replace=False)) if idx else []

    groups = {
        "해수부 조기종료": sample(K.index[K["is_mof"] & K["early2"]], 3000),
        "해수부 완주(비교군)": sample(K.index[K["is_mof"] & (K["short"] <= 0)], 3000),
        "다른 부처 조기종료": sample(K.index[~K["is_mof"] & K["early2"]], 3000),
        "다른 부처 완주(비교군)": sample(K.index[~K["is_mof"] & (K["short"] <= 0)], 3000),
    }
    rows = []
    for name, roots in groups.items():
        a, na = successor_share(C, roots, same_biz=True)
        b, nb = successor_share(C, roots, same_biz=False)
        rows.append({"그룹": name, "확인한 사슬": f"{nb:,}", "(a) 같은 사업 안에서": fmt_pct(a),
                     "(b) 사업 무관": fmt_pct(b), "(b) − (a)": f"{(b - a) * 100:+.1f}%p" if pd.notna(a) and pd.notna(b) else "-"})
    out.append(nd.md_table(pd.DataFrame(rows)))
    out.append("\n_그룹마다 최대 3,000개 무작위 표본. (b)−(a)가 해수부 조기종료에서만 크면 사업이 바뀌며 번호가 새로 붙은 경우가 많다는 뜻._\n")

    path = os.path.join(folder, "_diag", "report_mof.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(f"완료 ({int(time.time() - t0)}초): {path}")


if __name__ == "__main__":
    main()
