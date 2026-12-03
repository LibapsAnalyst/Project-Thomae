#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
7편 성과 비교(H2)를 '2연차 이상 일찍 끊김' 기준으로 다시 계산한다.
=====================================================================

왜: report_chain3_init.md 의 H2는 '1연차 이상 일찍 끊김(번호 교체 제외)'과 완주를 비교했다.
    5~6편은 '2연차 이상' 기준이라, 7편도 같은 기준으로 맞춘다.

무엇을 바꾸나 (ntis_chain3.py 원본 파일은 건드리지 않음)
  - 계획 연차: 최초 설계 기준 (ntis_recalc_init.py 와 같은 정의)
  - H2 묶음: 완주(부족 연차 0) vs 2연차 이상 일찍 끊김(번호 교체 제외).
    1연차만 모자란 사슬은 어느 쪽에도 넣지 않는다.
  - 비교용으로 이전 버전(1연차 이상)도 같은 리포트에 함께 출력한다.
  - 나머지(F~H1, 칸 기준 30개, 가중평균 방식)는 원본과 동일.

실행 (ntis_chain*.py, ntis_recalc_init.py 와 같은 폴더, Anaconda Prompt)
  python ntis_h2_v2.py <데이터폴더>
  - 캐시를 쓰므로 엑셀은 다시 읽지 않는다. 후속 과제 찾기 때문에 몇 분~십여 분 걸릴 수 있다.

결과: <데이터폴더>/_diag/report_chain3_h2v2.md  (집계만)
"""

import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import ntis_recalc_init  # noqa: E402,F401  (import 하는 순간 계획 연차가 최초 설계 기준으로 바뀜)

START = "    # ---------------- H2."
END = '    path = os.path.join(folder, "_diag", "report_chain3.md")'

NEW_H2 = r'''    # ---------------- H2 (v2). 성과 비교 — 2연차 이상 기준 + 이전 버전(1연차 이상) 함께
    O = O[O["id"].isin(P["id"])].copy()
    O["root"] = O["id"].map(dict(zip(P["id"], P["root"])))
    O["type"] = O["type"].astype(str)
    cnt = O.groupby(["root", "type"]).size().unstack(fill_value=0)
    cnt.columns = [str(c) for c in cnt.columns]
    cnt = cnt.reindex(columns=OUT, fill_value=0)

    for title, flag in (("2연차 이상 일찍 끊김 (7편 본문 기준)", "true_early2"),
                        ("1연차 이상 일찍 끊김 (이전 버전, 비교용)", "true_early")):
        W = K[(K["last_year"] <= 2020)].copy()
        for t_ in OUT:
            W[t_] = cnt[t_].reindex(W.index).fillna(0).to_numpy()
        W["grp"] = np.where(~W["early"], "완주", np.where(W[flag], "조기 단절", "제외"))
        W = W[W["grp"] != "제외"]
        out.append(f"\n## H2 — 완주 vs {title}\n")
        out.append(f"대상: {COHORT[0]}~{COHORT[1]} 시작 & 마지막 연차 2020 이하 사슬 중 두 묶음 {len(W):,}개 "
                   "(번호 교체로 판단된 사슬, 기준보다 덜 모자란 사슬은 제외. "
                   "기술료·사업화는 2016년부터만 집계)\n")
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

        diffs = {f"{t_} 보유": [] for t_ in OUT}
        diffs.update({f"{t_}/억원": [] for t_ in OUT})
        weights = []
        for _, d in W.groupby(["mgroup", "exp_bin"], observed=True):
            a, b = d[d["grp"] == "완주"], d[d["grp"] == "조기 단절"]
            if len(a) < 30 or len(b) < 30:
                continue
            weights.append(len(b))
            ea, eb = a["fund"].sum() / 1e8, b["fund"].sum() / 1e8
            for t_ in OUT:
                diffs[f"{t_} 보유"].append((a[t_] > 0).mean() - (b[t_] > 0).mean())
                diffs[f"{t_}/억원"].append((a[t_].sum() / ea if ea > 0 else np.nan) - (b[t_].sum() / eb if eb > 0 else np.nan))
        n_early = int((W["grp"] == "조기 단절").sum())
        if weights:
            w = np.array(weights, float)
            res = {k: np.nansum(np.array(v) * w) / w[~np.isnan(np.array(v))].sum() for k, v in diffs.items()}
            out.append(f"\n같은 칸 안 비교 (완주 − 조기 단절, 두 묶음 모두 30개 이상인 칸 {len(weights)}개, "
                       f"조기 단절 {int(w.sum()):,}개 / 전체 {n_early:,}개 사슬 기준 가중평균):\n")
            out.append(nd.md_table(pd.DataFrame([{
                **{f"{t_} 보유 차이": f"{res[f'{t_} 보유'] * 100:+.1f}%p" for t_ in OUT},
                **{f"{t_}/억원 차이": f"{res[f'{t_}/억원']:+.3f}" for t_ in OUT}}])))
        else:
            out.append("\n비교할 칸이 부족합니다 (두 묶음 모두 30개 이상인 칸 없음).\n")

'''


def build_module():
    src_path = os.path.join(HERE, "ntis_chain3.py")
    with open(src_path, encoding="utf-8") as f:
        src = f.read()
    i, j = src.find(START), src.find(END)
    if i < 0 or j < 0 or j < i:
        sys.exit("ntis_chain3.py 에서 H2 구간을 찾지 못했습니다. 파일이 바뀌었는지 확인해 주세요.")
    src = src[:i] + NEW_H2 + src[j:]
    src = src.replace('"report_chain3.md"', '"report_chain3_h2v2.md"')
    mod = types.ModuleType("ntis_chain3_h2v2")
    mod.__file__ = src_path
    exec(compile(src, src_path, "exec"), mod.__dict__)
    return mod


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        sys.exit(1)
    m = build_module()
    sys.argv = ["ntis_chain3_h2v2", args[0]]
    m.main()
