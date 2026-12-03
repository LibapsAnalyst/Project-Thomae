#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
NTIS R&D 데이터(과제/성과) 1차 진단 스크립트
=============================================

목적
- 원본 데이터를 밖으로 내보내지 않고, '집계 결과'만 담긴 리포트(report.md)를 만든다.
- 리포트에는 과제명·기관명·연구책임자·요약문 같은 개별 값이 들어가지 않는다.
  (건수·비율·분포만 기록, 5건 미만 칸은 "<5"로 가림)

확인하는 것
  A. 파일 목록: 파일·시트별 행 수, 컬럼명, 컬럼별 결측 비율
  B. 과제정보
     B1. 연도별 과제 수
     B2. 총연구기간 분포 (1년 이하 / 1~2년 / 2~3년 / 3~5년 / 5년 초과)
     B3. [첫 관문] 다년도 과제가 해마다 등장하는지, 협약 시점에 한 번만 등장하는지
     B4. 이전과제고유번호 채움 비율과, 그 번호가 데이터 안에서 실제로 찾아지는 비율
     B5. 신규/계속 구분 분포
     B6. 부처별 과제 수 (상위 15)
  C. 성과정보 (논문/특허/기술료/사업화 등)
     C1. 성과 유형별·발생연도별 건수
     C2. 성과의 과제고유번호가 과제정보에서 찾아지는 비율 (연결률)

사용법 (본인 PC에서 실행)
  pip install pandas openpyxl python-calamine
  (python-calamine은 엑셀을 몇 배 빠르게 읽게 해줌. 설치가 안 되면 빼도 동작함)
  python ntis_diagnose.py <데이터폴더> --skip-inventory

  예) python ntis_diagnose.py "C:/Users/me/ntis_data"
  -> <데이터폴더>/_diag/report.md 가 생긴다. 이 파일만 열어 보고 공유하면 된다.
  --skip-inventory 를 빼면 컬럼별 결측 집계(A)까지 해서 더 오래 걸린다.
  공동위탁정보 파일은 과제 분석에 섞지 않는다.

주의
- 데이터 폴더 안의 .csv / .xlsx / .xls 를 모두 읽는다.
- 컬럼명이 리스트와 조금 달라도 키워드로 찾는다. 못 찾은 항목은 리포트에 "컬럼 없음"으로 적힌다.
"""

import os
import re
import sys
from collections import Counter

import pandas as pd

SMALL_CELL = 5  # 이 값 미만의 건수는 "<5"로 가림
SKIP_DIRS = {"_diag"}


# ----------------------------------------------------------------------------
# 유틸
# ----------------------------------------------------------------------------
def norm(s):
    """컬럼명 비교용 정규화: 공백·괄호·특수문자 제거"""
    return re.sub(r"[\s\(\)\[\]_\-/·.]", "", str(s))


def find_col(cols, include_any, exclude_any=()):
    """include_any 중 하나를 포함하고 exclude_any는 포함하지 않는 첫 컬럼"""
    for c in cols:
        n = norm(c)
        if any(norm(k) in n for k in include_any) and not any(norm(x) in n for x in exclude_any):
            return c
    return None


def mask_n(n):
    try:
        n = int(n)
    except Exception:
        return str(n)
    return f"<{SMALL_CELL}" if 0 < n < SMALL_CELL else f"{n:,}"


def pct(a, b):
    return "-" if not b else f"{a / b * 100:.1f}%"


def md_table(df):
    """의존성 없이 마크다운 표 만들기"""
    if df is None or len(df) == 0:
        return "_(데이터 없음)_\n"
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
    for _, row in df.iterrows():
        lines.append("| " + " | ".join(str(v) for v in row.values) + " |")
    return "\n".join(lines) + "\n"


def parse_date(series):
    """20190301, '2019-03-01', '2019.03.01', 20190301.0 등을 날짜로"""
    s = series.astype(str).str.replace(r"\.0$", "", regex=True).str.replace(r"\D", "", regex=True).str[:8]
    return pd.to_datetime(s, format="%Y%m%d", errors="coerce")


def to_year(series):
    s = series.astype(str).str.extract(r"((?:19|20)\d{2})")[0]
    return pd.to_numeric(s, errors="coerce").astype("Int64")


def clean_id(series):
    s = series.astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    return s.where(~s.isin(["", "nan", "None", "NaN", "<NA>"]))


# ----------------------------------------------------------------------------
# 읽기 — 파일(시트)마다 딱 한 번만, 한 줄씩 흘려 읽는다
#   - xlsx: python-calamine이 있으면 그걸로(빠름), 없으면 openpyxl read-only
#   - csv : CHUNK 행씩 나눠 읽음
# ----------------------------------------------------------------------------
CHUNK = 200_000     # CSV를 한 번에 읽는 행 수
XL_CHUNK = 20_000   # 엑셀에서 한 번에 모으는 행 수. 메모리가 부족하면 줄인다.
HEADER_KEYS = ["과제고유번호", "성과발생년도", "성과발생연도", "총연구기간"]

try:
    import python_calamine  # noqa: F401
    HAS_CALAMINE = True
except ImportError:
    HAS_CALAMINE = False


def detect_encoding(path):
    with open(path, "rb") as f:
        raw = f.read(2_000_000)
    if raw.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    try:
        raw.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError as e:
        if e.start >= len(raw) - 4:
            return "utf-8"
    return "cp949"


def _cell(v):
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = str(v)
    return s if s.strip() != "" else None


def iter_xlsx_rows(path, sheet):
    """엑셀을 한 줄씩 흘려 읽는다 (파일 전체를 메모리에 올리지 않음)"""
    if HAS_CALAMINE:
        try:
            from python_calamine import CalamineWorkbook
            wb = CalamineWorkbook.from_path(path)
            sh = wb.get_sheet_by_name(sheet) if isinstance(sheet, str) else wb.get_sheet_by_index(sheet or 0)
            for row in sh.iter_rows():
                yield row
            return
        except Exception as e:  # noqa
            print(f"  [안내] calamine 실패 → openpyxl로 읽음 ({e})")
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb[sheet] if isinstance(sheet, str) else wb.worksheets[sheet or 0]
    try:
        for row in ws.iter_rows(values_only=True):
            yield row
    finally:
        wb.close()


def xlsx_sheet_names(path):
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True)
    names = wb.sheetnames
    wb.close()
    return names


def find_header_row(rows):
    """제목 줄이 위에 몇 줄 있는 엑셀 대비: 핵심 컬럼명이 있는 행을 헤더로"""
    for i, r in enumerate(rows):
        vals = [norm(v) for v in r if v is not None]
        if any(norm(k) in v for k in HEADER_KEYS for v in vals):
            return i
    return 0


class Source:
    """CSV 파일 하나 또는 엑셀 시트 하나"""

    def __init__(self, path, sheet=None):
        self.path, self.sheet = path, sheet
        base = os.path.basename(path)
        self.is_csv = sheet is None
        self.name = base if self.is_csv or sheet == 0 else f"{base} [{sheet}]"
        self.header = 0
        if self.is_csv:
            self.enc = detect_encoding(path)
            self.columns = [str(c) for c in pd.read_csv(path, encoding=self.enc, nrows=0).columns]
        else:
            self.enc = None
            top = []
            for i, r in enumerate(iter_xlsx_rows(path, sheet)):
                top.append(list(r))
                if i >= 14:
                    break
            self.header = find_header_row(top)
            hdr = top[self.header] if top else []
            self.columns = [str(c) if c is not None else f"(빈컬럼{j})" for j, c in enumerate(hdr)]

    def chunks(self, usecols=None):
        if self.is_csv:
            yield from pd.read_csv(self.path, encoding=self.enc, dtype=str, usecols=usecols,
                                   chunksize=CHUNK, low_memory=False, encoding_errors="replace")
            return
        cols = self.columns
        idx = [cols.index(c) for c in usecols] if usecols else list(range(len(cols)))
        names = [cols[j] for j in idx]
        buf = []
        for i, r in enumerate(iter_xlsx_rows(self.path, self.sheet)):
            if i <= self.header:
                continue
            buf.append([_cell(r[j]) if j < len(r) else None for j in idx])
            if len(buf) >= XL_CHUNK:
                yield pd.DataFrame(buf, columns=names, dtype=object)
                buf = []
        if buf:
            yield pd.DataFrame(buf, columns=names, dtype=object)


def list_sources(folder):
    out, files = [], []
    for root, dirs, fs in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        files += [os.path.join(root, f) for f in sorted(fs) if not f.startswith("~$")]
    for p in files:
        ext = p.lower().rsplit(".", 1)[-1] if "." in p else ""
        try:
            if ext == "csv":
                out.append(Source(p))
            elif ext == "xlsx":
                sheets = xlsx_sheet_names(p)
                for sh in sheets:
                    out.append(Source(p, sh if len(sheets) > 1 else 0))
        except Exception as e:  # noqa
            print(f"[경고] 읽기 실패: {os.path.basename(p)} -> {e}")
    return out


OUTCOME_TYPES = ["논문", "특허", "기술료", "사업화", "인력양성", "연수지원", "기술실시", "기술이전"]


def classify(src):
    """파일 이름으로 먼저 구분하고, 애매하면 컬럼으로 판단"""
    nm = src.name
    if "공동위탁" in nm:
        return "공동위탁", None          # 총연구기간이 있어도 과제정보와 섞지 않는다
    if "사업과제" in nm or "과제정보" in nm:
        return "과제", None
    for t in OUTCOME_TYPES:
        if t in nm:
            return "성과", t
    cols = src.columns
    has_period = find_col(cols, ["총연구기간시작"]) is not None
    has_outcome_year = find_col(cols, ["성과발생년도", "성과발생연도"]) is not None
    if has_outcome_year and not has_period:
        return "성과", "유형미상"
    if has_period:
        return "과제", None
    return "기타", None


def is_blank(s):
    return s.isna() | s.astype(str).str.strip().isin(["", "nan", "None"])


def project_colmap(cols):
    return {
        "year": find_col(cols, ["제출년도", "과제수행연도", "과제수행년도", "기준년도", "수행년도"]),
        "id": find_col(cols, ["과제고유번호"], ["이전", "주관", "상위", "총괄"]),
        "prev": find_col(cols, ["이전과제고유번호"]),
        "newcont": find_col(cols, ["신규계속구분", "계속과제여부"], ["코드"]),
        "start": find_col(cols, ["총연구기간시작"]),
        "end": find_col(cols, ["총연구기간종료"]),
        "ministry": find_col(cols, ["부처명"], ["성과"]),
        "biztype": find_col(cols, ["사업구분"]),
    }


def outcome_colmap(cols):
    return {"year": find_col(cols, ["성과발생년도", "성과발생연도"]),
            "id": find_col(cols, ["과제고유번호"], ["이전", "주관", "상위", "총괄"])}


def _strip(df, c):
    return df[c].astype("string").str.strip() if c else pd.NA


def compact_project(df, m):
    t = pd.DataFrame(index=df.index)
    t["year"] = to_year(df[m["year"]]) if m["year"] else pd.NA
    t["id"] = clean_id(df[m["id"]]) if m["id"] else pd.NA
    t["prev"] = clean_id(df[m["prev"]]) if m["prev"] else pd.NA
    t["newcont"] = _strip(df, m["newcont"])
    t["start"] = parse_date(df[m["start"]]) if m["start"] else pd.NaT
    t["end"] = parse_date(df[m["end"]]) if m["end"] else pd.NaT
    t["ministry"] = _strip(df, m["ministry"])
    t["biztype"] = _strip(df, m["biztype"])
    for c in ("newcont", "ministry", "biztype"):
        t[c] = t[c].astype("category")
    return t


# ----------------------------------------------------------------------------
# A. 파일 목록 (집계는 main의 한 번 읽기에서 같이 함)
# ----------------------------------------------------------------------------
def section_inventory(sources, kinds, inv):
    out = ["## A. 파일 목록과 컬럼 구조\n"]
    summary = [{"파일[시트]": s.name, "분류": k + (f"({sub})" if sub else ""),
                "헤더 행": s.header + 1, "행 수": f"{inv[s.name][0]:,}" if s.name in inv else "-",
                "열 수": len(s.columns)}
               for s, (k, sub) in zip(sources, kinds)]
    out.append(md_table(pd.DataFrame(summary)))
    groups = {}
    for s, (k, sub) in zip(sources, kinds):
        if s.name not in inv:
            continue
        key = k + (f"({sub})" if sub else "")
        n, miss = inv[s.name]
        g = groups.setdefault(key, [0, Counter(), Counter()])
        g[0] += n
        g[1].update(miss)
        g[2].update({c: n for c in miss})
    for key, (n, miss, present) in groups.items():
        out.append(f"\n### {key} — 컬럼별 결측 비율 (전체 {n:,}행)\n")
        rows = [{"컬럼": c, "컬럼이 있는 행 비율": pct(present[c], n), "결측 비율": pct(miss[c], present[c])}
                for c in present]
        out.append(md_table(pd.DataFrame(rows)))
    return "\n".join(out)


def section_projects(p, found):
    out = ["## B. 과제정보\n", "### 찾은 컬럼\n"]
    rows = []
    for name, m in found.items():
        for k, label in [("year", "연도"), ("id", "과제고유번호"), ("prev", "이전과제고유번호"),
                         ("newcont", "신규/계속"), ("start", "총연구기간 시작"), ("end", "총연구기간 종료"),
                         ("ministry", "부처명"), ("biztype", "사업구분")]:
            rows.append({"파일[시트]": name, "항목": label, "매칭된 컬럼": m[k] or "컬럼 없음"})
    out.append(md_table(pd.DataFrame(rows)))

    if p.empty:
        out.append("\n과제정보 파일을 찾지 못했습니다.\n")
        return "\n".join(out), set()

    n = len(p)
    ids = set(p["id"].dropna())
    out.append(f"\n- 전체 행 수: {n:,}\n- 고유 과제고유번호 수: {len(ids):,}\n"
               f"- 과제고유번호 결측 행: {pct(int(p['id'].isna().sum()), n)}\n")

    # B1
    out.append("\n### B1. 연도별 행 수 / 고유 과제 수\n")
    g = p.groupby("year").agg(행수=("id", "size"), 고유과제수=("id", "nunique")).reset_index()
    g["행수"] = g["행수"].map(mask_n)
    g["고유과제수"] = g["고유과제수"].map(mask_n)
    out.append(md_table(g.rename(columns={"year": "연도"})))

    # B2
    out.append("\n### B2. 총연구기간 분포 (과제고유번호 기준, 중복 제거)\n")
    u = p.dropna(subset=["id"]).sort_values("year").drop_duplicates("id", keep="last").copy()
    u["dur_y"] = (u["end"] - u["start"]).dt.days / 365.25
    bins = [-1e9, 1.05, 2.05, 3.05, 5.05, 1e9]
    labels = ["1년 이하", "1~2년", "2~3년", "3~5년", "5년 초과"]
    u["dur_bin"] = pd.cut(u["dur_y"], bins=bins, labels=labels)
    d = u["dur_bin"].value_counts(dropna=False).reindex(labels + [pd.NA] if u["dur_bin"].isna().any() else labels)
    d = d.fillna(0).astype(int)
    tot = int(d.sum())
    dt = pd.DataFrame({"기간": [str(i) if not pd.isna(i) else "날짜 결측" for i in d.index],
                       "과제 수": [mask_n(v) for v in d.values],
                       "비율": [pct(v, tot) for v in d.values]})
    out.append(md_table(dt))
    if u["dur_y"].notna().any():
        q = u["dur_y"].quantile([0.25, 0.5, 0.75])
        out.append(f"\n- 총연구기간(년) 사분위: 25%={q[0.25]:.2f}, 중앙값={q[0.5]:.2f}, 75%={q[0.75]:.2f}\n")

    # B3: 첫 관문
    out.append("\n### B3. [첫 관문] 다년도 과제가 해마다 등장하는가\n")
    yrs_obs = p.dropna(subset=["id", "year"]).groupby("id")["year"].nunique()
    u = u.set_index("id")
    u["obs_years"] = yrs_obs.reindex(u.index)
    data_min, data_max = p["year"].min(), p["year"].max()
    u["exp_years"] = u["end"].dt.year - u["start"].dt.year + 1
    # 데이터 기간 안에 기간 전체가 들어오는 다년도 과제만
    inside = u[(u["dur_y"] > 1.05) & (u["start"].dt.year >= data_min) & (u["end"].dt.year <= data_max)].copy()
    out.append(f"- 데이터 연도 범위: {data_min}~{data_max}\n")
    out.append(f"- 판정 대상(총연구기간 1년 초과 & 기간 전체가 데이터 범위 안): {mask_n(len(inside))}개 과제\n")
    if len(inside):
        inside["cover"] = inside["obs_years"] / inside["exp_years"]
        oc = inside["obs_years"].value_counts().sort_index()
        out.append("\n관측된 연도 수 분포:\n")
        out.append(md_table(pd.DataFrame({"관측 연도 수": oc.index.astype(int),
                                          "과제 수": [mask_n(v) for v in oc.values],
                                          "비율": [pct(v, len(inside)) for v in oc.values]})))
        once = (inside["obs_years"] == 1).mean()
        full = (inside["cover"] >= 0.99).mean()
        out.append(f"\n- 한 번만 등장: {once * 100:.1f}%\n- 계획 기간 전 연도에 등장: {full * 100:.1f}%\n"
                   f"- 평균 커버리지(관측 연도 / 계획 연도): {inside['cover'].mean() * 100:.1f}%\n")
        if once >= 0.7:
            verdict = ("**협약 시점 1회 등장형에 가깝습니다.** 연차별 추적(생존·조기종료 프록시)은 어렵고, "
                       "'기간 구조 + 성과 흐름' 기술 분석 쪽으로 가야 합니다.")
        elif full >= 0.6:
            verdict = ("**연차 등장형에 가깝습니다.** 과제를 연도별로 추적할 수 있어, "
                       "계획 종료 전 사라지는 과제(조기종료 프록시)와 연속성 분석이 가능합니다.")
        else:
            verdict = ("**혼합형입니다.** 사업·부처별로 등장 방식이 다를 수 있으니 "
                       "부처·사업구분별로 쪼개서 다시 봐야 합니다.")
        out.append(f"\n판정(자동, 참고용): {verdict}\n")

    # B4
    out.append("\n### B4. 이전과제고유번호\n")
    if p["prev"].notna().any():
        g = p.groupby("year").apply(lambda x: pd.Series({
            "채움 비율": pct(int(x["prev"].notna().sum()), len(x)),
            "데이터 안에서 찾아짐": pct(int(x["prev"].isin(ids).sum()), int(x["prev"].notna().sum())),
        })).reset_index().rename(columns={"year": "연도"})
        out.append(md_table(g))
        self_ref = (p["prev"] == p["id"]).sum()
        out.append(f"\n- 이전과제고유번호 = 자기 과제고유번호인 행: {mask_n(self_ref)}\n")
    else:
        out.append("이전과제고유번호 컬럼이 없거나 전부 비어 있습니다.\n")

    # B5
    out.append("\n### B5. 신규/계속 구분 (연도 × 구분)\n")
    if p["newcont"].notna().any():
        ct = pd.crosstab(p["year"], p["newcont"].astype(str))
        ct = ct.map(mask_n) if hasattr(ct, "map") else ct.applymap(mask_n)
        out.append(md_table(ct.reset_index().rename(columns={"year": "연도"})))
    else:
        out.append("신규/계속 컬럼이 없습니다.\n")

    # B6
    out.append("\n### B6. 부처별 고유 과제 수 (상위 15)\n")
    if p["ministry"].notna().any():
        m = p.dropna(subset=["id"]).groupby("ministry", observed=True)["id"].nunique().sort_values(ascending=False).head(15)
        out.append(md_table(pd.DataFrame({"부처": m.index, "고유 과제 수": [mask_n(v) for v in m.values]})))
    if p["biztype"].notna().any():
        out.append("\n사업구분별 고유 과제 수:\n")
        b = p.dropna(subset=["id"]).groupby("biztype", observed=True)["id"].nunique().sort_values(ascending=False).head(15)
        out.append(md_table(pd.DataFrame({"사업구분": b.index, "고유 과제 수": [mask_n(v) for v in b.values]})))

    return "\n".join(out), ids


# ----------------------------------------------------------------------------
# C. 성과정보
# ----------------------------------------------------------------------------
def section_outcomes(out_stats):
    out = ["## C. 성과정보\n"]
    if not out_stats:
        out.append("성과정보 파일을 찾지 못했습니다.\n")
        return "\n".join(out)
    agg = {}
    for st in out_stats:
        a = agg.setdefault(st["sub"], {"files": 0, "n": 0, "miss": 0, "nonnull": 0, "linked": 0,
                                       "ids": set(), "years": Counter(), "noid": 0})
        a["files"] += 1
        for k in ("n", "miss", "nonnull", "linked"):
            a[k] += st[k]
        a["ids"] |= st["ids"]
        a["years"] += st["years"]
        a["noid"] += int(not st["has_id"])
    summ = [{"유형": sub, "파일 수": a["files"], "행 수": f"{a['n']:,}",
             "과제고유번호 컬럼 없는 파일": a["noid"],
             "과제고유번호 결측": pct(a["miss"], a["n"]),
             "과제정보와 연결률": pct(a["linked"], a["nonnull"]),
             "연결된 고유 과제 수": mask_n(len(a["ids"]))} for sub, a in agg.items()]
    out.append("### C2. 유형별 요약과 과제 연결률\n")
    out.append(md_table(pd.DataFrame(summ)))
    out.append("\n### C1. 성과 유형 × 발생연도 건수\n")
    yt = pd.DataFrame({sub: a["years"] for sub, a in agg.items()}).fillna(0).astype(int).sort_index()
    yt = yt.apply(lambda col: col.map(mask_n))
    yt.index.name = "발생연도"
    out.append(md_table(yt.reset_index()))
    return "\n".join(out)


# ----------------------------------------------------------------------------
def main():
    import gc
    import time

    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        sys.exit(1)
    folder = args[0]
    outdir = args[1] if len(args) > 1 else os.path.join(folder, "_diag")
    os.makedirs(outdir, exist_ok=True)
    do_inv = "--skip-inventory" not in sys.argv
    t0 = time.time()

    print("엑셀 읽기: " + ("python-calamine (빠름)" if HAS_CALAMINE
                         else "openpyxl  (pip install python-calamine 하면 훨씬 빨라짐)"))
    print("파일 확인 중 (헤더만 읽음)...")
    sources = list_sources(folder)
    if not sources:
        print("읽을 파일이 없습니다 (.csv/.xlsx).")
        sys.exit(1)
    kinds = [classify(s) for s in sources]
    cnt = Counter(k + (f"({sub})" if sub else "") for k, sub in kinds)
    print("  " + ", ".join(f"{k} {v}개" for k, v in cnt.items()))

    # 과제 먼저 읽어야 성과 연결률을 계산할 수 있다
    order = sorted(range(len(sources)), key=lambda i: {"과제": 0, "성과": 1}.get(kinds[i][0], 2))
    inv, proj_parts, found, out_stats = {}, [], {}, []
    ids = set()
    for step, i in enumerate(order, 1):
        src, (kind, sub) = sources[i], kinds[i]
        if kind in ("기타", "공동위탁") and not do_inv:
            continue
        m = project_colmap(src.columns) if kind == "과제" else outcome_colmap(src.columns) if kind == "성과" else {}
        need = sorted({c for c in m.values() if c})
        if kind == "성과" and not ids and proj_parts:
            ids = set(pd.concat([p["id"] for p in proj_parts]).dropna())
        print(f"[{step}/{len(order)}] {src.name} ({kind}{f'·{sub}' if sub else ''}) "
              f"- 경과 {int(time.time() - t0)}초", flush=True)
        n, miss = 0, Counter()
        st = {"sub": sub, "n": 0, "miss": 0, "nonnull": 0, "linked": 0, "ids": set(),
              "years": Counter(), "has_id": bool(m.get("id"))}
        parts_here = []
        try:
            for df in src.chunks(usecols=None if do_inv else need):
                n += len(df)
                if do_inv:
                    for c in df.columns:
                        miss[c] += int(is_blank(df[c]).sum())
                if kind == "과제":
                    parts_here.append(compact_project(df, m))
                elif kind == "성과":
                    st["n"] += len(df)
                    if m["id"]:
                        idc = clean_id(df[m["id"]])
                        st["miss"] += int(idc.isna().sum())
                        st["nonnull"] += int(idc.notna().sum())
                        hit = idc[idc.isin(ids)]
                        st["linked"] += len(hit)
                        st["ids"].update(hit.unique())
                    if m["year"]:
                        st["years"].update({int(k): int(v) for k, v in to_year(df[m["year"]]).value_counts().items()})
                del df
        except Exception as e:  # noqa
            print(f"  [경고] 읽기 실패, 건너뜀: {e}")
            continue
        if kind == "과제":
            proj_parts += parts_here
            found[src.name] = m
        elif kind == "성과":
            out_stats.append(st)
        inv[src.name] = (n, miss)
        gc.collect()

    parts = ["# NTIS 데이터 1차 진단 리포트\n",
             f"_집계 결과만 포함. {SMALL_CELL}건 미만은 '<{SMALL_CELL}'로 가림. "
             "원본 값(과제명·기관명·요약문 등)은 포함하지 않음._\n"]
    parts.append(section_inventory(sources, kinds, inv) if do_inv else
                 "## A. 파일 목록\n\n(--skip-inventory로 결측 집계 생략)\n\n"
                 + md_table(pd.DataFrame([{"분류": k, "파일 수": v} for k, v in cnt.items()])))
    print("과제 집계 중...")
    p = pd.concat(proj_parts, ignore_index=True) if proj_parts else pd.DataFrame()
    uniq = {}
    for name, m in found.items():
        uniq.setdefault(tuple(sorted((k, v or "") for k, v in m.items())), (name, m))
    found_view = {f"{nm} 외 같은 구조" if len(found) > 1 else nm: m for nm, m in uniq.values()}
    sec_b, _ = section_projects(p, found_view)
    parts.append(sec_b)
    parts.append(section_outcomes(out_stats))

    path = os.path.join(outdir, "report.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n\n".join(parts))
    print(f"완료 ({int(time.time() - t0)}초): {path}")
    print("공유 전에 report.md를 한 번 열어 개별 과제를 알아볼 수 있는 내용이 없는지 확인하세요.")


if __name__ == "__main__":
    main()
