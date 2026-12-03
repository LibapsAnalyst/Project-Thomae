#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
NTIS 과제 사슬 분석 — 3차 (착시 걷어내기 + 같은 조건끼리 비교)
================================================================

2차 결과에서 확인할 것 세 가지
  F. 착시 점검: 연도별 이전번호 채움률과 조기종료 후보 비율을 나란히 보고,
     분석 대상을 2013~2020년 시작 과제로 좁힌다.
  G. 번호만 바뀐 것인지 확인: 일찍 끊긴 사슬의 마지막 해 또는 다음 해에
     '같은 수행기관 + 같은 사업'에서 새 사슬이 시작됐는지, 과제명이 비슷한지 본다.
     (과제명 비교는 PC 안에서만 하고, 리포트에는 건수·비율만 남긴다)
  H. 같은 조건끼리 비교: 계획 연차 × 시작연도 구성을 맞춘 '보정 조기종료율'을
     부처 계열·연구개발단계별로 계산하고, 완주 vs 조기종료의 성과 차이를
     같은 부처 계열 × 계획 연차 안에서 비교한다.

사용법 (ntis_diagnose.py, ntis_chain.py 와 같은 폴더)
  python ntis_chain3.py <데이터폴더>
  - 사업명·수행기관·과제명이 추가로 필요해서 첫 실행은 엑셀을 다시 읽는다(15~20분).
    결과는 <데이터폴더>/_diag/cache3_proj.pkl 에 저장 → 두 번째부터 빠름.
  - cache 파일에는 과제명·기관 정보가 들어 있으니 절대 공유하지 않는다.
  - 결과: <데이터폴더>/_diag/report_chain3.md (집계만)
"""

import os
import re
import sys
import time
from collections import defaultdict

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ntis_diagnose as nd   # noqa: E402
import ntis_chain as ch      # noqa: E402

COHORT = (2013, 2020)        # 분석 대상 시작연도
SMALL = nd.SMALL_CELL
OUT = ch.OUT_TYPES


# ----------------------------------------------------------------------------
# 읽기 (사업명·기관·과제명 추가)
# ----------------------------------------------------------------------------
def colmap3(cols):
    m = ch.proj_colmap(cols)
    m["biz"] = nd.find_col(cols, ["사업명"], ["내역", "성과"])
    m["orgno"] = nd.find_col(cols, ["사업자등록번호"], ["연구책임자", "위탁", "공동"])
    m["orgname"] = nd.find_col(cols, ["과제수행기관명"])
    m["title"] = nd.find_col(cols, ["과제명"], ["영문", "위탁", "주관", "총괄"])
    return m


def load3(folder, refresh):
    d = os.path.join(folder, "_diag")
    os.makedirs(d, exist_ok=True)
    cp, co = os.path.join(d, "cache3_proj.pkl"), os.path.join(d, "cache_out.pkl")
    if not refresh and os.path.exists(cp) and os.path.exists(co):
        print("캐시 사용")
        return pd.read_pickle(cp), pd.read_pickle(co)
    if not os.path.exists(co):
        print("cache_out.pkl 이 없어 ntis_chain.py 방식으로 성과도 같이 읽습니다.")
        _, O = ch.load(folder, True)
    else:
        O = pd.read_pickle(co)
    t0 = time.time()
    print("파일 확인 중 (몇 분 걸림)...")
    sources = nd.list_sources(folder)
    parts, found = [], {}
    for k, src in enumerate(sources, 1):
        kind, _ = nd.classify(src)
        if kind != "과제":
            continue
        m = colmap3(src.columns)
        if not m["id"]:
            continue
        found[src.name] = m
        need = sorted({c for c in m.values() if c})
        print(f"[{k}/{len(sources)}] {src.name} - 경과 {int(time.time() - t0)}초", flush=True)
        for df in src.chunks(usecols=need):
            t = nd.compact_project(df, m)
            t["fund"] = ch.to_num(df[m["fund"]]) if m["fund"] else np.nan
            for key in ("stage", "biz", "orgno", "orgname", "title"):
                t[key] = df[m[key]].astype("string").str.strip() if m[key] else pd.NA
            t["stage"] = t["stage"].astype("category")
            t["biz"] = t["biz"].astype("category")
            parts.append(t)
    P = pd.concat(parts, ignore_index=True)
    P["org"] = P["orgno"].where(P["orgno"].notna() & (P["orgno"].str.len() > 3), P["orgname"]).astype("category")
    P = P.drop(columns=["orgno", "orgname"])
    P.to_pickle(cp)
    miss = {k: sum(1 for m in found.values() if not m[k]) for k in ("biz", "orgno", "orgname", "title")}
    print(f"읽기 완료 {int(time.time() - t0)}초. 컬럼 못 찾은 시트 수: {miss}")
    return P, O


# ----------------------------------------------------------------------------
# G. 번호 교체(후속 과제) 찾기
# ----------------------------------------------------------------------------
_NUM = re.compile(r"[\s\(\)\[\]<>〈〉「」『』·,._\-:;/]|\d+(차|단계|년도|년|차년도)?")


def bigrams(s):
    if not isinstance(s, str):
        return frozenset()
    s = _NUM.sub("", s)
    return frozenset(s[i:i + 2] for i in range(len(s) - 1))


def jacc(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def find_successors(C, roots, cap=300):
    """roots 각각에 대해, 마지막 연차 해 또는 다음 해에 같은 기관·같은 사업에서 시작한 다른 사슬을 찾는다"""
    idx = defaultdict(list)
    ok = C["org"].notna() & C["biz"].notna()
    for r, o, b, y in zip(C.index[ok], C.loc[ok, "org"], C.loc[ok, "biz"], C.loc[ok, "first_year"]):
        idx[(o, b, int(y))].append(r)
    grams = {}

    def g(r):
        if r not in grams:
            grams[r] = bigrams(C.at[r, "title_first"])
        return grams[r]

    res = {}
    for r in roots:
        o, b, L = C.at[r, "org"], C.at[r, "biz"], C.at[r, "last_year"]
        if pd.isna(o) or pd.isna(b):
            res[r] = (np.nan, np.nan, np.nan)
            continue
        cands = [c for y in (int(L), int(L) + 1) for c in idx.get((o, b, y), []) if c != r][:cap]
        if not cands:
            res[r] = (False, False, False)
            continue
        tr = bigrams(C.at[r, "title_last"])
        best, near = 0.0, False
        for c in cands:
            s = jacc(tr, g(c))
            if s > best:
                best = s
            if s >= 0.5 and pd.notna(C.at[c, "end_last"]) and pd.notna(C.at[r, "end_last"]) \
                    and abs((C.at[c, "end_last"] - C.at[r, "end_last"]).days) <= 400:
                near = True
        res[r] = (True, best >= 0.5, near)
    return pd.DataFrame.from_dict(res, orient="index", columns=["succ_any", "succ_title", "succ_title_end"])


# ----------------------------------------------------------------------------
# 보조
# ----------------------------------------------------------------------------
def exp_bin(s):
    return pd.cut(s.astype(float), [1, 2, 3, 5, 100], labels=["2연차", "3연차", "4~5연차", "6연차 이상"])


def std_rates(df, group, flag, cells, min_cell=20):
    """계획 연차 × 시작연도 구성을 전체와 같게 맞춘 직접표준화 비율"""
    w = df.groupby(cells, observed=True).size()
    w = w / w.sum()
    rows = []
    for gv, d in df.groupby(group, observed=True):
        if len(d) < 200:
            continue
        cr = d.groupby(cells, observed=True)[flag].agg(["mean", "size"])
        cr = cr[cr["size"] >= min_cell]
        ww = w.reindex(cr.index).fillna(0)
        cover = ww.sum()
        std = (cr["mean"] * ww).sum() / cover if cover > 0 else np.nan
        rows.append((str(gv), len(d), d[flag].mean(), std, cover))
    out = pd.DataFrame(rows, columns=["g", "n", "raw", "std", "cover"]).sort_values("n", ascending=False)
    return out


def fmt_pct(x):
    return "-" if pd.isna(x) else f"{x * 100:.1f}%"


# ----------------------------------------------------------------------------
def main():
    import warnings
    warnings.filterwarnings("ignore")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        sys.exit(1)
    folder = args[0]
    t0 = time.time()
    P, O = load3(folder, "--refresh" in sys.argv)
    print("사슬 만드는 중...")
    P, C, meta = ch.build_chains(P)
    data_max = int(P["year"].max())
    C = ch.classify_status(C, data_max)
    first = P.sort_values(["year", "start"]).drop_duplicates("root", keep="first").set_index("root")
    last = P.sort_values(["year", "end"]).drop_duplicates("root", keep="last").set_index("root")
    C["org"] = first["org"].astype("string")
    C["biz"] = first["biz"].astype("string")
    C["title_first"] = first["title"]
    C["title_last"] = last["title"]
    C["mgroup"] = C["ministry"].map(lambda m: ch.MINISTRY_GROUP.get(m, m) if isinstance(m, str) else "미상")
    C["exp_bin"] = exp_bin(C["exp_n"])

    out = ["# NTIS 과제 사슬 분석 리포트 (3차)\n",
           f"_집계 결과만 포함. {SMALL}건 미만은 '<{SMALL}'. 과제명·기관명은 PC 안에서만 비교에 쓰였고 리포트에는 없음._\n"]

    # ---------------- F. 착시 점검
    out.append("## F. 착시 점검: 이전번호 채움률 vs 조기종료 후보 비율\n")
    fill = P.groupby("year").apply(lambda x: x["prev"].notna().mean())
    cont = P.groupby("year").apply(lambda x: (x["newcont"].astype(str).str.contains("계속")).mean())
    J = C[C["judge"]]
    er = J.groupby("first_year").agg(n=("early", "size"), e1=("early", "mean"), e2=("early2", "mean"))
    rows = []
    for y in sorted(set(fill.index) | set(er.index)):
        rows.append({"연도": int(y), "이전번호 채움률": fmt_pct(fill.get(y)),
                     "계속과제 비율": fmt_pct(cont.get(y)),
                     "그해 시작 사슬 조기종료(1+)": fmt_pct(er["e1"].get(y)) if y in er.index else "-",
                     "조기종료(2+)": fmt_pct(er["e2"].get(y)) if y in er.index else "-"})
    out.append(nd.md_table(pd.DataFrame(rows)))
    corr = pd.concat([fill.rename("fill"), er["e2"]], axis=1).dropna()
    if len(corr) > 3:
        out.append(f"\n- 연도별 이전번호 채움률과 조기종료(2+) 비율의 상관계수: {corr['fill'].corr(corr['e2']):.2f}\n")
    out.append(f"- 이후 분석은 **{COHORT[0]}~{COHORT[1]}년에 시작한 판정 대상 사슬**만 쓴다.\n")

    K = C[C["judge"] & C["first_year"].between(*COHORT)].copy()
    out.append(f"- 대상 사슬 수: {len(K):,} / 조기종료 후보(1+) {fmt_pct(K['early'].mean())}, "
               f"(2+) {fmt_pct(K['early2'].mean())}\n")

    # ---------------- G. 번호 교체 확인
    print("후속 과제 찾는 중 (몇 분 걸릴 수 있음)...")
    early_roots = K.index[K["early"]].tolist()
    comp = K.index[~K["early"]]
    base_roots = comp.to_series().sample(min(len(comp), 10000), random_state=0).tolist() if len(comp) else []
    S_e = find_successors(C, early_roots)
    S_b = find_successors(C, base_roots)
    K = K.join(S_e)
    out.append("\n## G. 끊긴 사슬 뒤에 '같은 기관 + 같은 사업'의 새 과제가 이어졌나\n")
    out.append("마지막 연차 해 또는 다음 해에 같은 수행기관·같은 사업에서 시작한 다른 사슬이 있는지 확인. "
               "완주 사슬(무작위 표본)에도 같은 기준을 적용해 '원래 그 정도는 흔한지'와 비교한다.\n")

    def share(S, col):
        v = S[col].dropna()
        return fmt_pct(v.astype(bool).mean()) if len(v) else "-"

    tb = pd.DataFrame([
        {"기준": "같은 기관+사업에서 새 사슬 시작", "조기종료 후보": share(S_e, "succ_any"), "완주(비교군)": share(S_b, "succ_any")},
        {"기준": "그중 과제명이 비슷함(유사도 0.5+)", "조기종료 후보": share(S_e, "succ_title"), "완주(비교군)": share(S_b, "succ_title")},
        {"기준": "과제명 비슷 + 계획 종료일이 원래와 비슷(±13개월)", "조기종료 후보": share(S_e, "succ_title_end"), "완주(비교군)": "-"},
    ])
    out.append(nd.md_table(tb))
    out.append(f"\n- 기관·사업 정보가 없어 확인 못 한 조기종료 후보: {fmt_pct(S_e['succ_any'].isna().mean()) if len(S_e) else '-'}\n")

    K["renum"] = K["succ_title"].fillna(False).astype(bool) & K["early"]
    K["true_early"] = K["early"] & ~K["renum"]
    K["true_early2"] = K["early2"] & ~K["renum"]
    out.append("\n'과제명이 비슷한 후속 과제가 있는 경우'를 번호 교체로 보고 빼면:\n")
    out.append(nd.md_table(pd.DataFrame([
        {"지표": "조기종료 후보(1+)", "보정 전": fmt_pct(K["early"].mean()), "번호 교체 제외 후": fmt_pct(K["true_early"].mean())},
        {"지표": "조기종료 후보(2+)", "보정 전": fmt_pct(K["early2"].mean()), "번호 교체 제외 후": fmt_pct(K["true_early2"].mean())},
    ])))
    out.append("\n계획 연차별 (번호 교체 제외 후):\n")
    t = K.groupby("exp_bin", observed=True).agg(n=("early", "size"), raw=("early2", "mean"),
                                                  ren=("renum", "mean"), adj=("true_early2", "mean"))
    out.append(nd.md_table(pd.DataFrame({"계획 연차": t.index.astype(str), "사슬 수": [f"{x:,}" for x in t["n"]],
                                         "조기종료(2+) 보정 전": [fmt_pct(x) for x in t["raw"]],
                                         "번호 교체로 판단": [fmt_pct(x) for x in t["ren"]],
                                         "조기종료(2+) 보정 후": [fmt_pct(x) for x in t["adj"]]})))

    # ---------------- H1. 구성 보정 비율
    out.append("\n## H1. 같은 조건으로 맞춘 조기종료율 (번호 교체 제외, 2+ 기준)\n")
    out.append("보정: 각 그룹의 '계획 연차 × 시작연도' 구성을 전체 평균 구성으로 맞춰 다시 계산(직접표준화). "
               "'보정 커버'는 비교에 쓰인 칸이 전체 구성의 몇 %를 덮는지.\n")
    for key, label in (("mgroup", "부처 계열"), ("stage", "연구개발단계"), ("biztype", "사업구분")):
        r = std_rates(K, key, "true_early2", ["exp_bin", "first_year"])
        out.append(f"\n{label}:\n")
        out.append(nd.md_table(pd.DataFrame({label: r["g"], "사슬 수": [f"{x:,}" for x in r["n"]],
                                             "단순 비율": [fmt_pct(x) for x in r["raw"]],
                                             "보정 비율": [fmt_pct(x) for x in r["std"]],
                                             "보정 커버": [fmt_pct(x) for x in r["cover"]]}).head(15)))

    # ---------------- H2. 성과 비교 (같은 칸 안에서)
    out.append("\n## H2. 완주 vs 조기종료(번호 교체 제외)의 성과 — 같은 부처 계열 × 계획 연차 안에서 비교\n")
    O = O[O["id"].isin(P["id"])].copy()
    O["root"] = O["id"].map(dict(zip(P["id"], P["root"])))
    O["type"] = O["type"].astype(str)
    cnt = O.groupby(["root", "type"]).size().unstack(fill_value=0)
    cnt.columns = [str(c) for c in cnt.columns]
    cnt = cnt.reindex(columns=OUT, fill_value=0)
    W = K[(K["last_year"] <= 2020)].copy()
    for t_ in OUT:
        W[t_] = cnt[t_].reindex(W.index).fillna(0).to_numpy()
    W["grp"] = np.where(W["true_early"], "조기종료", np.where(~W["early"], "완주", "번호 교체"))
    W = W[W["grp"] != "번호 교체"]
    out.append(f"대상: {COHORT[0]}~{COHORT[1]} 시작 & 마지막 연차 2020 이전 사슬 {len(W):,}개 "
               "(기술료·사업화는 2016년부터만 집계되므로 2016년 이전 종료 사슬은 과소 집계될 수 있음)\n")

    rows = []
    for gname, d in W.groupby("grp"):
        eok = d["fund"].sum() / 1e8 if d["fund"].notna().any() else np.nan
        r = {"그룹": gname, "사슬 수": f"{len(d):,}"}
        for t_ in OUT:
            r[f"{t_} 보유"] = fmt_pct((d[t_] > 0).mean())
        for t_ in OUT:
            r[f"{t_}/억원"] = f"{d[t_].sum() / eok:.3f}" if eok and eok > 0 else "-"
        rows.append(r)
    out.append("\n단순 비교:\n")
    out.append(nd.md_table(pd.DataFrame(rows)))

    # 칸 안 비교: 같은 mgroup × exp_bin 에서 (완주 − 조기종료) 차이를 조기종료 수로 가중평균
    diffs = {f"{t_} 보유": [] for t_ in OUT}
    diffs.update({f"{t_}/억원": [] for t_ in OUT})
    weights = []
    for _, d in W.groupby(["mgroup", "exp_bin"], observed=True):
        a, b = d[d["grp"] == "완주"], d[d["grp"] == "조기종료"]
        if len(a) < 30 or len(b) < 30:
            continue
        weights.append(len(b))
        ea, eb = a["fund"].sum() / 1e8, b["fund"].sum() / 1e8
        for t_ in OUT:
            diffs[f"{t_} 보유"].append((a[t_] > 0).mean() - (b[t_] > 0).mean())
            diffs[f"{t_}/억원"].append((a[t_].sum() / ea if ea > 0 else np.nan) - (b[t_].sum() / eb if eb > 0 else np.nan))
    if weights:
        w = np.array(weights, float)
        res = {k: np.nansum(np.array(v) * w) / w[~np.isnan(np.array(v))].sum() for k, v in diffs.items()}
        out.append(f"\n같은 칸 안 비교 (완주 − 조기종료, {len(weights)}개 칸, 조기종료 {int(w.sum()):,}개 사슬 기준 가중평균):\n")
        out.append(nd.md_table(pd.DataFrame([{
            **{f"{t_} 보유 차이": f"{res[f'{t_} 보유'] * 100:+.1f}%p" for t_ in OUT},
            **{f"{t_}/억원 차이": f"{res[f'{t_}/억원']:+.3f}" for t_ in OUT}}])))
        out.append("\n_억원당 차이가 작고 보유율 차이만 크다면, 성과 차이의 상당 부분은 '연구비·기간이 적어서'로 설명된다. "
                   "억원당으로도 차이가 크다면 일찍 끝난 과제가 들인 돈 대비 성과도 낮다는 뜻이다(원인은 알 수 없음)._\n")
    else:
        out.append("\n비교할 칸이 부족합니다.\n")

    path = os.path.join(folder, "_diag", "report_chain3.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(f"완료 ({int(time.time() - t0)}초): {path}")
    print("cache 파일(과제명·기관 포함)은 공유하지 말고 report_chain3.md 만 보여주세요.")


if __name__ == "__main__":
    main()
