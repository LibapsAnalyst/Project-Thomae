"""계획 연차를 '첫 연차의 계획(최초 설계)'으로 잡으면 결과가 어떻게 달라지는지 확인.
지금까지는 '마지막 연차의 계획(연장·단축 반영)'으로 계획 연차를 잡았다.

실행 (ntis_chain.py 와 같은 폴더에서):
  python ntis_plan_check.py <데이터폴더>
결과: <데이터폴더>/_diag/report_plan_check.md  (집계만, 5건 미만은 <5)
"""
import os, sys
import numpy as np
import pandas as pd
import ntis_diagnose as nd
from ntis_chain import load, build_chains

COHORT = (2013, 2020)   # 다른 분석과 같은 시작연도 범위


def exp_years(start, end):
    dur = (end - start).dt.days / 365.25
    return np.ceil((dur - 0.25).clip(lower=0.01)).astype("Int64")


def judged(C, end_col, data_max):
    e = exp_years(C["start"], C[end_col])
    ok = e.notna() & (e >= 2) & ~C["left_cens"] & (C[end_col].dt.year < data_max)
    ok &= C["first_year"].between(*COHORT)
    short = (e - C["n_years"]).astype("Int64")
    return pd.DataFrame({"exp": e, "short": short, "ok": ok})


def bin_exp(e):
    return pd.cut(e.astype(float), [1, 2, 3, 5, 100], labels=["2연차", "3연차", "4~5연차", "6연차 이상"])


def rate_by(df, key, label):
    g = df.groupby(key, observed=True).agg(n=("short", "size"),
                                            done=("short", lambda s: (s <= 0).sum()),
                                            e2=("short", lambda s: (s >= 2).sum()))
    return nd.md_table(pd.DataFrame({
        label: g.index.astype(str),
        "판정 사슬": [nd.mask_n(x) for x in g["n"]],
        "완주": [nd.pct(d, n) for d, n in zip(g["done"], g["n"])],
        "2연차+ 단절": [nd.pct(e, n) for e, n in zip(g["e2"], g["n"])],
    }))


def main():
    folder = sys.argv[1]
    P, O = load(folder, False)
    P, C, meta = build_chains(P)
    data_max = int(P["year"].max())

    diff = (C["end_last"] - C["end_first"]).dt.days
    C["plan_change"] = np.select([diff > 31, diff < -31], ["연장", "단축"], "변경 없음")

    A = judged(C, "end_last", data_max)    # 지금까지 쓴 정의
    B = judged(C, "end_first", data_max)   # 최초 설계 기준

    out = ["# 계획 연차 정의 점검 (최초 설계 vs 최종 계획)\n",
           f"시작연도 {COHORT[0]}~{COHORT[1]}, 다년도·왼쪽 절단 아님·계획 종료가 데이터 끝 이전인 사슬.\n"]

    a = C[A["ok"]].assign(exp=A["exp"], short=A["short"])
    b = C[B["ok"]].assign(exp=B["exp"], short=B["short"])

    out.append("\n## 1. 전체 비율 비교\n")
    rows = []
    for name, d in [("최종 계획 기준 (기존)", a), ("최초 설계 기준", b)]:
        n = len(d)
        rows.append({"정의": name, "판정 사슬": nd.mask_n(n),
                     "완주": nd.pct(int((d["short"] <= 0).sum()), n),
                     "1연차+ 단절": nd.pct(int((d["short"] >= 1).sum()), n),
                     "2연차+ 단절": nd.pct(int((d["short"] >= 2).sum()), n)})
    out.append(nd.md_table(pd.DataFrame(rows)))

    out.append("\n## 2. 계획 연차별 (최종 계획 기준, 기존)\n")
    out.append(rate_by(a.assign(b=bin_exp(a["exp"])), "b", "계획 연차"))
    out.append("\n## 3. 계획 연차별 (최초 설계 기준)\n")
    out.append(rate_by(b.assign(b=bin_exp(b["exp"])), "b", "최초 계획 연차"))

    out.append("\n## 4. 계획 변경 유형별 (최초 설계 기준으로 판정)\n")
    out.append(rate_by(b, "plan_change", "계획 변경"))

    out.append("\n## 5. 최초 계획 연차 × 계획 변경 (최초 설계 기준, 사슬 수)\n")
    t = pd.crosstab(bin_exp(b["exp"]), b["plan_change"])
    t = t.reindex(columns=[c for c in ["변경 없음", "연장", "단축"] if c in t.columns])
    t = t.map(nd.mask_n) if hasattr(t, "map") else t.applymap(nd.mask_n)
    t.insert(0, "최초 계획 연차", t.index.astype(str))
    out.append(nd.md_table(t.reset_index(drop=True)))

    # ------------------------------------------------------------------
    # 6~7. 단기·장기 과제 비중 (처음 보고 싶었던 수치)
    #  계획 연차는 첫 연차에 이미 정해지므로 최근 시작 과제도 오른쪽 절단 없이 셀 수 있다.
    # ------------------------------------------------------------------
    C["exp_init"] = exp_years(C["start"], C["end_first"])
    C["len_bin"] = pd.cut(C["exp_init"].astype(float), [0, 1, 2, 3, 5, 100],
                          labels=["단년", "2연차", "3연차", "4~5연차", "6연차 이상"])
    cols = ["단년", "2연차", "3연차", "4~5연차", "6연차 이상"]

    N = C[~C["left_cens"] & (C["first_year"] >= 2008) & C["len_bin"].notna()]
    out.append("\n## 6. 새로 시작한 과제의 최초 계획 연차 비중 (시작연도별, 과제 수 기준)\n")
    ct = pd.crosstab(N["first_year"], N["len_bin"])
    ct = ct.reindex(columns=[c for c in cols if c in ct.columns], fill_value=0)
    sh = ct.div(ct.sum(axis=1), axis=0)
    t6 = pd.DataFrame({"시작연도": ct.index.astype(str), "새 과제 수": [nd.mask_n(x) for x in ct.sum(axis=1)]})
    for c in sh.columns:
        t6[c] = [f"{v*100:.1f}%" for v in sh[c]]
    out.append(nd.md_table(t6))

    out.append("\n## 7. 해마다 집행된 정부연구비 중 계획 연차별 비중 (진행 중인 과제 전체, 연구비 기준)\n")
    Q = P[["root", "year", "fund"]].copy()
    Q["len_bin"] = Q["root"].map(C["len_bin"])
    Q = Q[Q["len_bin"].notna() & Q["fund"].notna()]
    ft = Q.pivot_table(index="year", columns="len_bin", values="fund", aggfunc="sum", observed=True)
    ft = ft.reindex(columns=[c for c in cols if c in ft.columns]).fillna(0)
    fs = ft.div(ft.sum(axis=1), axis=0)
    t7 = pd.DataFrame({"연도": fs.index.astype(str)})
    for c in fs.columns:
        t7[c] = [f"{v*100:.1f}%" for v in fs[c]]
    out.append(nd.md_table(t7))
    out.append("\n_계획 연차는 첫 연차에 적힌 총연구기간(최초 설계) 기준. "
               "2007년 이전에 시작한 과제도 첫 기록의 총연구기간으로 계획 연차를 잡았다._\n")

    out.append("\n_자료: 과학기술정보통신부, NTIS R&D데이터(2007~2024). 필자 집계._\n")
    path = os.path.join(folder, "_diag", "report_plan_check.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print("\n".join(out))
    print(f"\n저장: {path}")


if __name__ == "__main__":
    main()
