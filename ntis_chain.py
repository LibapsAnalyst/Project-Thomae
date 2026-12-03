#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
NTIS 과제 사슬(연차 연결) 분석 — 2차 진단
==========================================

배경
- 1차 진단 결과, 과제고유번호는 '연차마다 새로 붙는 번호'이고
  계속과제는 '이전과제고유번호'로 전년도 번호를 가리킨다.
- 이 스크립트는 이전과제고유번호를 따라 연차들을 이어 붙여
  '과제 사슬(= 하나의 다년도 과제)'을 만들고, 계획 기간과 실제 이어진 기간을 비교한다.

만드는 것 (report_chain.md, 집계만 포함 / 5건 미만은 "<5")
  D1. 사슬 구성: 사슬 수, 사슬 길이 분포, 분기·공백·왼쪽 절단(2007 이전 시작)
  D2. 계획 대비 실제: 완주 / 조기종료 후보 / 관측 불가, 부족 연차 수, 계획 종료일 변경
  D3. 시작연도별 조기종료 후보 비율
  D4. 부처 계열별·연구개발단계별 조기종료 후보 비율
  E1. 상태별 성과 (논문·특허·기술료·사업화) 보유 비율과 평균 건수
  E2. 계획 기간 구간별 성과
  E3. 사슬 종료 후 성과가 나오는 시차

사용법 (ntis_diagnose.py 와 같은 폴더에 두고 Anaconda Prompt에서)
  python ntis_chain.py <데이터폴더>
  - 첫 실행은 엑셀을 다시 읽어서 15분 안팎 걸린다.
  - 읽은 결과를 <데이터폴더>/_diag/cache_*.pkl 로 저장해 두므로 두 번째부터는 1~2분이면 끝난다.
    (캐시는 본인 PC에만 두고 공유하지 않는다)
  - 엑셀을 다시 읽고 싶으면 --refresh 를 붙인다.

해석 주의 (리포트에도 적힘)
  - '조기종료 후보'는 계획 연차보다 사슬이 짧게 끝난 과제다. 실제 중단 외에
    번호 연결 누락, 과제 통합·분할, 입력 방식 차이도 섞여 있다. 원인(평가 탈락 등)은 이 데이터로 알 수 없다.
  - 성과 비교는 상관관계일 뿐 인과가 아니다.
"""

import os
import sys
import math
import time
from collections import Counter

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ntis_diagnose as nd  # noqa: E402  (같은 폴더의 1차 진단 스크립트를 재사용)

SMALL = nd.SMALL_CELL
OUT_TYPES = ["논문", "특허", "기술료", "사업화"]

MINISTRY_GROUP = {
    "과학기술부": "과기정통부 계열", "교육과학기술부": "교과부(2008~12, 교육+과학)",
    "미래창조과학부": "과기정통부 계열", "과학기술정보통신부": "과기정통부 계열",
    "교육인적자원부": "교육부 계열", "교육부": "교육부 계열",
    "중소기업청": "중기부 계열", "중소벤처기업부": "중기부 계열",
    "산업자원부": "산업부 계열", "지식경제부": "산업부 계열", "산업통상자원부": "산업부 계열",
    "농림부": "농식품부 계열", "농림수산식품부": "농식품부 계열", "농림축산식품부": "농식품부 계열",
    "건설교통부": "국토부 계열", "국토해양부": "국토부 계열", "국토교통부": "국토부 계열",
    "해양수산부": "해수부", "정보통신부": "과기정통부 계열",
}


# ----------------------------------------------------------------------------
# 읽기 (캐시)
# ----------------------------------------------------------------------------
def proj_colmap(cols):
    m = nd.project_colmap(cols)
    m["fund"] = nd.find_col(cols, ["정부연구비", "정부지원연구개발비"])
    m["stage"] = nd.find_col(cols, ["연구개발단계"], ["코드"])
    return m


def to_num(s):
    return pd.to_numeric(s.astype("string").str.replace(",", "", regex=False), errors="coerce")


def load(folder, refresh):
    cache_dir = os.path.join(folder, "_diag")
    os.makedirs(cache_dir, exist_ok=True)
    cp, co = os.path.join(cache_dir, "cache_proj.pkl"), os.path.join(cache_dir, "cache_out.pkl")
    if not refresh and os.path.exists(cp) and os.path.exists(co):
        print("캐시 사용 (엑셀 다시 읽지 않음)")
        return pd.read_pickle(cp), pd.read_pickle(co)

    t0 = time.time()
    print("파일 확인 중 (몇 분 걸림)...")
    sources = nd.list_sources(folder)
    proj, outs = [], []
    for k, src in enumerate(sources, 1):
        kind, sub = nd.classify(src)
        if kind == "과제":
            m = proj_colmap(src.columns)
            if not m["id"]:          # 유의문 시트 등 데이터가 아닌 시트는 건너뜀
                continue
            need = sorted({c for c in m.values() if c})
            print(f"[{k}/{len(sources)}] {src.name} - 경과 {int(time.time() - t0)}초", flush=True)
            for df in src.chunks(usecols=need):
                t = nd.compact_project(df, m)
                t["fund"] = to_num(df[m["fund"]]) if m["fund"] else np.nan
                t["stage"] = (df[m["stage"]].astype("string").str.strip() if m["stage"] else pd.NA)
                t["stage"] = t["stage"].astype("category")
                proj.append(t)
        elif kind == "성과" and sub in OUT_TYPES:
            m = nd.outcome_colmap(src.columns)
            if not m["id"]:
                continue
            need = sorted({c for c in m.values() if c})
            print(f"[{k}/{len(sources)}] {src.name} - 경과 {int(time.time() - t0)}초", flush=True)
            for df in src.chunks(usecols=need):
                o = pd.DataFrame({"id": nd.clean_id(df[m["id"]]),
                                  "oyear": nd.to_year(df[m["year"]]) if m["year"] else pd.NA})
                o["type"] = sub
                outs.append(o.dropna(subset=["id"]))
    P = pd.concat(proj, ignore_index=True)
    O = pd.concat(outs, ignore_index=True)
    O["type"] = O["type"].astype("category")
    P.to_pickle(cp)
    O.to_pickle(co)
    print(f"읽기 완료 {int(time.time() - t0)}초, 캐시 저장")
    return P, O


# ----------------------------------------------------------------------------
# 사슬 만들기
# ----------------------------------------------------------------------------
def build_chains(P):
    P = P.dropna(subset=["id"]).sort_values(["year", "end"]).drop_duplicates("id", keep="last").copy()
    idset = set(P["id"])
    has_prev = P["prev"].notna()
    linked = has_prev & P["prev"].isin(idset)
    parent = dict(zip(P.loc[linked, "id"], P.loc[linked, "prev"]))

    root_of = {}
    loops = 0
    for x0 in P["id"].values:
        if x0 in root_of:
            continue
        path, x, seen = [], x0, set()
        while x in parent and x not in root_of:
            if x in seen or len(path) > 80:
                loops += 1
                break
            seen.add(x)
            path.append(x)
            x = parent[x]
        r = root_of.get(x, x)
        for p in path:
            root_of[p] = r
        root_of.setdefault(x0, r)
        root_of.setdefault(x, r)
    P["root"] = P["id"].map(root_of)

    # 한 이전번호를 두 개 이상이 가리키는 경우(분기)
    succ = P.loc[linked, "prev"].value_counts()
    n_branch_prev = int((succ > 1).sum())

    first = P.sort_values(["year", "start"]).drop_duplicates("root", keep="first").set_index("root")
    last = P.sort_values(["year", "end"]).drop_duplicates("root", keep="last").set_index("root")
    g = P.groupby("root")
    C = pd.DataFrame({
        "first_year": g["year"].min(),
        "last_year": g["year"].max(),
        "n_rec": g.size(),
        "n_years": g["year"].nunique(),
        "fund": g["fund"].sum(min_count=1),
    })
    C["start"] = first["start"]
    C["end_first"] = first["end"]
    C["end_last"] = last["end"]
    C["ministry"] = first["ministry"].astype("string")
    C["biztype"] = first["biztype"].astype("string")
    C["stage"] = first["stage"].astype("string")
    C["left_cens"] = first["prev"].notna() & ~first["prev"].isin(idset)  # 시작 전 연차가 데이터 밖
    C["gap"] = C["n_years"] < (C["last_year"] - C["first_year"] + 1)
    C["branch"] = C["n_rec"] > C["n_years"]
    meta = {"loops": loops, "branch_prev": n_branch_prev,
            "rows": len(P), "linked_rows": int(linked.sum()), "prev_rows": int(has_prev.sum())}
    return P, C, meta


def classify_status(C, data_max):
    dur = (C["end_last"] - C["start"]).dt.days / 365.25
    C["dur_y"] = dur
    C["exp_n"] = np.ceil((dur - 0.25).clip(lower=0.01)).astype("Int64")
    C["end_year"] = C["end_last"].dt.year.astype("Int64")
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


# ----------------------------------------------------------------------------
# 리포트
# ----------------------------------------------------------------------------
def vc_table(s, label, order=None):
    v = s.value_counts()
    if order:
        v = v.reindex([o for o in order if o in v.index] + [i for i in v.index if i not in order])
    tot = int(v.sum())
    return nd.md_table(pd.DataFrame({label: v.index.astype(str), "사슬 수": [nd.mask_n(x) for x in v.values],
                                     "비율": [nd.pct(x, tot) for x in v.values]}))


def rate_table(df, key, label, min_n=200, top=None, by_index=False):
    g = df.groupby(key, observed=True).agg(n=("early", "size"), e1=("early", "sum"), e2=("early2", "sum"))
    g = g[g["n"] >= min_n]
    g = g.sort_index() if by_index else g.sort_values("n", ascending=False)
    if top:
        g = g.head(top)
    return nd.md_table(pd.DataFrame({
        label: g.index.astype(str), "판정 대상 사슬": [f"{x:,}" for x in g["n"]],
        "조기종료 후보(1연차+)": [nd.pct(a, b) for a, b in zip(g["e1"], g["n"])],
        "조기종료 후보(2연차+)": [nd.pct(a, b) for a, b in zip(g["e2"], g["n"])]}))


def report(P, C, O, meta, data_min, data_max):
    out = ["# NTIS 과제 사슬 분석 리포트 (2차)\n",
           f"_집계 결과만 포함. {SMALL}건 미만은 '<{SMALL}'. 원본 값은 포함하지 않음._\n",
           "> 해석 주의: '조기종료 후보'는 계획 연차보다 짧게 끝난 사슬이다. 실제 중단 외에 번호 연결 누락, "
           "과제 통합·분할, 회계연도와 협약기간의 어긋남이 섞여 있다. 1연차 부족은 이런 잡음이 크므로 "
           "2연차 이상 부족을 더 보수적인 지표로 본다. 성과 비교는 인과가 아니다.\n"]

    # D1
    out.append("## D1. 사슬 구성\n")
    out.append(f"- 연차 기록 수: {meta['rows']:,}\n"
               f"- 이전과제고유번호가 있는 기록: {meta['prev_rows']:,} (그중 데이터 안에서 연결됨 {meta['linked_rows']:,})\n"
               f"- 만들어진 사슬 수: {len(C):,}\n"
               f"- 하나의 이전번호를 2개 이상이 이어받은 경우(분기): {meta['branch_prev']:,}\n"
               f"- 같은 해에 기록이 2개 이상인 사슬: {nd.pct(int(C['branch'].sum()), len(C))}\n"
               f"- 중간에 빈 해가 있는 사슬: {nd.pct(int(C['gap'].sum()), len(C))}\n"
               f"- 시작 연차가 데이터 밖(대부분 2007 이전 시작): {nd.pct(int(C['left_cens'].sum()), len(C))}\n"
               f"- 순환 연결(데이터 오류): {meta['loops']:,}\n")
    out.append("\n사슬 길이(이어진 연도 수) 분포:\n")
    ny = C["n_years"].clip(upper=10).map(lambda x: "10년 이상" if x >= 10 else f"{x}년")
    out.append(vc_table(ny, "길이", [f"{i}년" for i in range(1, 10)] + ["10년 이상"]))

    # D2
    out.append("\n## D2. 계획 대비 실제\n")
    order = ["단년 과제", "완주", "조기종료 후보(1연차 부족)", "조기종료 후보(2연차 이상 부족)",
             "관측 불가(시작이 2007 이전)", "관측 불가(계획 종료가 데이터 끝 이후)", "판정 불가(날짜 결측)"]
    out.append(vc_table(C["status"], "상태", order))
    J = C[C["judge"]]
    out.append(f"\n판정 대상(다년도, 시작·끝 모두 데이터 안): {len(J):,}개 사슬\n")
    out.append(f"- 조기종료 후보(1연차+): {nd.pct(int(J['early'].sum()), len(J))}\n"
               f"- 조기종료 후보(2연차+): {nd.pct(int(J['early2'].sum()), len(J))}\n")
    out.append("\n부족 연차 수 분포 (판정 대상):\n")
    sh = J["short"].clip(lower=-1, upper=4).map(
        lambda x: "계획보다 김(+)" if x < 0 else ("계획과 같음" if x == 0 else ("4연차 이상 부족" if x >= 4 else f"{x}연차 부족")))
    out.append(vc_table(sh, "부족 연차", ["계획보다 김(+)", "계획과 같음", "1연차 부족", "2연차 부족", "3연차 부족", "4연차 이상 부족"]))
    out.append("\n계획 종료일 변경 (첫 연차 vs 마지막 연차의 총연구기간 종료일, 2년 이상 사슬):\n")
    M = C[(C["n_years"] >= 2) & C["end_first"].notna() & C["end_last"].notna()]
    diff = (M["end_last"] - M["end_first"]).dt.days
    chg = pd.Series(np.select([diff > 31, diff < -31], ["연장", "단축"], "변경 없음"), index=M.index)
    out.append(vc_table(chg, "변경", ["변경 없음", "연장", "단축"]))

    # D3
    out.append("\n## D3. 시작연도별 조기종료 후보 비율 (판정 대상)\n")
    out.append(rate_table(J, "first_year", "시작연도", min_n=SMALL, by_index=True))
    out.append("\n_최근 시작 과제는 계획 종료가 데이터 끝 이전인 짧은 과제만 판정 대상에 남아 비교가 치우칠 수 있다._\n")

    # D4
    out.append("\n## D4. 그룹별 조기종료 후보 비율 (판정 대상, 200개 이상 그룹)\n")
    J = J.copy()
    J["mgroup"] = J["ministry"].map(lambda m: MINISTRY_GROUP.get(m, m) if isinstance(m, str) else "미상")
    out.append("\n부처 계열 (정부조직 개편으로 이름이 바뀐 부처를 묶음):\n")
    out.append(rate_table(J, "mgroup", "부처 계열", top=15))
    out.append("\n연구개발단계:\n")
    out.append(rate_table(J, "stage", "연구개발단계"))
    out.append("\n사업구분:\n")
    out.append(rate_table(J, "biztype", "사업구분"))
    J["dur_bin"] = pd.cut(J["exp_n"].astype(float), [1, 2, 3, 5, 100], labels=["2연차", "3연차", "4~5연차", "6연차 이상"])
    out.append("\n계획 연차:\n")
    out.append(rate_table(J, "dur_bin", "계획 연차", by_index=True))

    # E. 성과
    out.append("\n## E. 성과 (사슬 단위로 합산)\n")
    O = O[O["id"].isin(P["id"])].copy()
    O["root"] = O["id"].map(dict(zip(P["id"], P["root"])))
    O["type"] = O["type"].astype(str)
    cnt = O.groupby(["root", "type"]).size().unstack(fill_value=0)
    cnt.columns = [str(c) for c in cnt.columns]
    cnt = cnt.reindex(columns=OUT_TYPES, fill_value=0)
    W = C[(C["last_year"] >= 2016) & (C["last_year"] <= 2020) & ~C["left_cens"]].copy()
    for t in OUT_TYPES:
        W[t] = cnt[t].reindex(W.index).fillna(0).to_numpy()
    out.append(f"\n비교 창: 마지막 연차가 2016~2020인 사슬 {len(W):,}개 "
               "(기술료·사업화가 2016년부터만 있고, 종료 후 성과가 쌓일 시간을 4년 이상 주기 위함)\n")

    def outcome_table(df, key, label, min_n=200):
        rows = []
        for k, d in df.groupby(key, observed=True):
            if len(d) < min_n:
                continue
            r = {label: str(k), "사슬 수": f"{len(d):,}"}
            for t in OUT_TYPES:
                r[f"{t} 보유"] = nd.pct(int((d[t] > 0).sum()), len(d))
            for t in OUT_TYPES:
                r[f"{t} 평균"] = f"{d[t].mean():.2f}"
            rows.append(r)
        return nd.md_table(pd.DataFrame(rows))

    out.append("\n### E1. 상태별 성과\n")
    out.append(outcome_table(W, "status", "상태"))
    out.append("\n### E2. 사슬 길이별 성과 (상태 무관)\n")
    W["len_bin"] = pd.cut(W["n_years"], [0, 1, 2, 3, 5, 100], labels=["1년", "2년", "3년", "4~5년", "6년 이상"])
    out.append(outcome_table(W, "len_bin", "사슬 길이"))
    if W["fund"].notna().any():
        out.append("\n사슬 정부연구비 합계 대비 (억원당 평균 건수, 연구비 기록이 있는 사슬):\n")
        F = W[W["fund"] > 0]
        rows = []
        for k, d in F.groupby("len_bin", observed=True):
            if len(d) < 200:
                continue
            eok = d["fund"].sum() / 1e8
            rows.append({"사슬 길이": str(k), "사슬 수": f"{len(d):,}", "연구비 합계(억원)": f"{eok:,.0f}",
                         **{f"{t}/억원": f"{d[t].sum() / eok:.3f}" for t in OUT_TYPES}})
        out.append(nd.md_table(pd.DataFrame(rows)))

    out.append("\n### E3. 사슬 종료 후 성과 시차 (마지막 연차 2016~2018 사슬, 성과연도 − 마지막 연차)\n")
    E = O.merge(C[["last_year", "left_cens"]], left_on="root", right_index=True)
    E = E[(E["last_year"] >= 2016) & (E["last_year"] <= 2018) & ~E["left_cens"] & E["oyear"].notna()]
    lag = (E["oyear"].astype(int) - E["last_year"].astype(int)).clip(-3, 6)
    lt = pd.crosstab(lag.to_numpy(), E["type"].astype(str).to_numpy())
    lt.columns = [str(c) for c in lt.columns]
    lt.index = [("종료 3년+ 전" if i <= -3 else f"종료 {-i}년 전") if i < 0 else ("종료 연도" if i == 0 else (f"종료 후 {i}년" if i < 6 else "종료 후 6년+"))
                for i in lt.index]
    lt = lt[[t for t in OUT_TYPES if t in lt.columns]]
    pc = lt.div(lt.sum(axis=0), axis=1)
    pc = pc.map(lambda v: f"{v * 100:.1f}%") if hasattr(pc, "map") else pc.applymap(lambda v: f"{v * 100:.1f}%")
    pc.index.name = "시점"
    out.append(nd.md_table(pc.reset_index()))
    out.append("\n_종료 후에도 성과가 계속 나오므로, 최근에 끝난 사슬일수록 성과가 덜 잡혀 있다(오른쪽 절단)._\n")
    return "\n".join(out)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        sys.exit(1)
    folder = args[0]
    t0 = time.time()
    P, O = load(folder, "--refresh" in sys.argv)
    print("사슬 만드는 중...")
    P, C, meta = build_chains(P)
    data_min, data_max = int(P["year"].min()), int(P["year"].max())
    C = classify_status(C, data_max)
    print("리포트 작성 중...")
    md = report(P, C, O, meta, data_min, data_max)
    path = os.path.join(folder, "_diag", "report_chain.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(md)
    print(f"완료 ({int(time.time() - t0)}초): {path}")
    print("cache_*.pkl 은 원본에서 뽑은 자료라 공유하지 말고, report_chain.md 만 보여주세요.")


if __name__ == "__main__":
    import warnings
    warnings.filterwarnings("ignore")
    main()
