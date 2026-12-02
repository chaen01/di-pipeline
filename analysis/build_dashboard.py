"""analysis/repurchase_cohort.py의 계산 결과로 outputs/dashboard.html을 만든다.

대시보드의 모든 숫자는 이 스크립트가 분석 스크립트를 실행해 얻은 값이다(손으로 적은 숫자 없음).
차트는 외부 라이브러리 없이 SVG로 그리므로 인터넷 없이 HTML 파일 하나로 열린다.

실행: C:\\Users\\chaee\\anaconda3\\python.exe analysis/build_dashboard.py
"""
import contextlib
import io
import json
import runpy
import sys
from pathlib import Path

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]

# ---------- 1. 분석 스크립트 실행 (출력은 버리고 계산된 변수만 가져온다) ----------
_real_stdout = sys.stdout
with contextlib.redirect_stdout(io.TextIOWrapper(io.BytesIO(), encoding="utf-8")):
    ns = runpy.run_path(str(ROOT / "analysis" / "repurchase_cohort.py"))
sys.stdout = _real_stdout

first, comp, ztest = ns["first"], ns["comp"], ns["ztest"]
aug, sep, ff, non_ff_sep, pre, soc9 = (ns[k] for k in ["aug", "sep", "ff", "non_ff_sep", "pre", "soc9"])
obs_end, comparable, rev = ns["obs_end"], ns["comparable"], ns["rev"]


def rate(df):
    return float(df["repurchase"].mean())


def ci95(df):
    """재구매율의 95% 신뢰구간 (정규근사)."""
    p, n = rate(df), len(df)
    h = 1.96 * np.sqrt(p * (1 - p) / n)
    return [max(0.0, p - h), p + h]


def pval(a, b):
    return float(ztest(a["repurchase"].sum(), len(a), b["repurchase"].sum(), len(b))[1])


def grp(label, df, key=None):
    return {"label": label, "key": key or label, "n": int(len(df)), "rep": int(df["repurchase"].sum()),
            "rate": rate(df), "ci": ci95(df)}


# ---------- 2. 대시보드 데이터 ----------
months = sorted(first["cohort"].unique())
cohorts = []
for m in months:
    c = first[first["cohort"] == m]
    cohorts.append({
        "cohort": m, "n": int(len(c)), "rep": int(c["repurchase"].sum()), "rate": rate(c),
        "ff": int(c["fall_first"].sum()), "nonff": int((~c["fall_first"]).sum()),
        "comparable": m in comparable, "obs_end": obs_end[m].strftime("%Y-%m-%d"),
        "first_amt": float(c["first_amount"].mean()), "rep_amt": float(c["repeat_amount_30d"].mean()),
    })

channels = ["organic", "social_ad", "search_ad", "referral"]  # 색 순서 고정
comp_months = [m for m in months if m in comparable]
ch_series = []
for ch in channels:
    rows = []
    for m in comp_months:
        c = comp[(comp["signup_channel"] == ch) & (comp["cohort"] == m)]
        rows.append({"n": int(len(c)), "rate": rate(c)})
    ch_series.append({"name": ch, "points": rows})

soc_all = comp[comp["signup_channel"] == "social_ad"]
nonsoc = comp[comp["signup_channel"] != "social_ad"]

revenue = []
for label, key in [("8월 전체", ("2026-08", False)), ("9월 비캠페인", ("2026-09", False)),
                   ("9월 FALL_FIRST", ("2026-09", True))]:
    r = rev.loc[key]
    revenue.append({"label": label, "n": int(r["고객"]), "first": float(r["첫주문"]),
                    "repeat": float(r["재구매30일"]), "total": float(r["합계"])})

D = {
    "period": "2026-06-01 ~ 2026-10-31",
    "valid_orders": int(len(ns["valid"])),
    "customers": int(len(first)),
    "kpi": {
        "aug": grp("8월 코호트", aug), "sep": grp("9월 코호트", sep),
        "sep_nonff": grp("9월 비캠페인", non_ff_sep), "ff": grp("9월 FALL_FIRST", ff),
        "ff_share": float(sep["fall_first"].mean()),
        "p_sep_aug": pval(sep, aug), "p_nonff_aug": pval(non_ff_sep, aug),
        "p_ff_nonff": pval(ff, non_ff_sep), "std_rate": float(ns["std_rate"]),
    },
    "cohorts": cohorts,
    "split": [grp("8월 전체", aug, "aug"), grp("9월 전체", sep, "mix"),
              grp("9월 비캠페인", non_ff_sep, "nonff"), grp("9월 FALL_FIRST", ff, "ff")],
    "channels": {"months": comp_months, "series": ch_series,
                 "social": grp("social_ad", soc_all), "others": grp("그 외 채널", nonsoc)},
    "social": {"bars": [grp("6~8월 social_ad", pre, "nonff"), grp("9월 비캠페인 social_ad", soc9, "nonff"),
                        grp("9월 FALL_FIRST", ff, "ff")],
               "p_pre": pval(ff, pre), "p_soc9": pval(ff, soc9)},
    "revenue": revenue,
    "signups": {m: int(v) for m, v in ns["members"]["signup_ts"].dt.strftime("%Y-%m").value_counts().sort_index().items()},
}

# ---------- 3. HTML 생성 ----------
template = (ROOT / "analysis" / "dashboard_template.html").read_text(encoding="utf-8")
html = template.replace("/*__DATA__*/null", json.dumps(D, ensure_ascii=False))
out = ROOT / "outputs" / "dashboard.html"
out.write_text(html, encoding="utf-8")
print(f"저장: {out.relative_to(ROOT)} ({len(html):,} bytes)")
print(json.dumps(D["kpi"], ensure_ascii=False, indent=1))
