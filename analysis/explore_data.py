"""input/data/의 CSV 5개를 프로파일링한다 (/data:explore-data 스킬용).

csv-check 스킬이 이미 본 것(행 수, 빈 값, 상위 값, 월별 행 수, 키 연결)에 더해
평균·표준편차·백분위, 문자열 형식, 하위 빈도 값, 날짜 공백·요일, 파일 간 정합성을 본다.

실행: C:\\Users\\chaee\\anaconda3\\python.exe analysis/explore_data.py
"""
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parents[1] / "input" / "data"
DATE_COLS = {"members": ["signup_ts"], "orders": ["order_ts"], "events": ["event_ts"]}
FILES = ["members", "customers", "orders", "order_items", "events"]


def md(df):
    return df.to_markdown(index=False) if not df.empty else "(없음)"


# ---------- 1. 읽기 ----------
dfs = {}
for name in FILES:
    df = pd.read_csv(DATA / f"{name}.csv", dtype=str, keep_default_na=False)
    for c in df.columns:  # 빈 문자열을 결측으로
        df[c] = df[c].replace("", pd.NA)
    for c in DATE_COLS.get(name, []):
        df[c] = pd.to_datetime(df[c], format="mixed")
    if name == "order_items":
        df["qty"] = df["qty"].astype(int)
        df["unit_price"] = df["unit_price"].astype(int)
    dfs[name] = df

# ---------- 2. 열별 프로파일 ----------
for name, df in dfs.items():
    print(f"\n# {name} ({len(df):,}행 × {df.shape[1]}열)")
    n = len(df)
    rows = []
    for c in df.columns:
        s = df[c]
        nn = s.notna().sum()
        rows.append({
            "열": c,
            "비결측률": f"{nn / n:.1%}",
            "고유 값": f"{s.nunique():,}",
            "카디널리티": f"{s.nunique() / n:.3f}",
        })
    print(md(pd.DataFrame(rows)))

    # 문자열 열: 길이, 앞뒤 공백, 형식
    srows = []
    for c in df.columns:
        if c in DATE_COLS.get(name, []) or c in ("qty", "unit_price"):
            continue
        s = df[c].dropna().astype(str)
        if s.empty:
            continue
        pattern = s.str.replace(r"[0-9]", "9", regex=True).str.replace(r"[A-Za-z]", "A", regex=True)
        top_pat = pattern.value_counts()
        srows.append({
            "열": c,
            "길이(최소/최대)": f"{s.str.len().min()}/{s.str.len().max()}",
            "앞뒤 공백": int((s != s.str.strip()).sum()),
            "형식 수": len(top_pat),
            "대표 형식": f"{top_pat.index[0]} ({top_pat.iloc[0] / len(s):.1%})",
        })
    print("\n문자열 형식")
    print(md(pd.DataFrame(srows)))

    # 범주 열: 하위 빈도 값 (드문 값 찾기)
    cats = [c for c in df.columns if 1 < df[c].nunique() <= 50 and c not in DATE_COLS.get(name, [])
            and c not in ("qty",)]
    if cats:
        print("\n범주 열의 가장 드문 값")
        lrows = []
        for c in cats:
            vc = df[c].value_counts()
            lrows.append({"열": c, "가장 드문 값(행 수)": ", ".join(f"{k}({v:,})" for k, v in vc.tail(3).items())})
        print(md(pd.DataFrame(lrows)))

    # 수치 열
    nums = [c for c in ("qty", "unit_price") if c in df.columns]
    if nums:
        print("\n수치 분포")
        d = df[nums].describe(percentiles=[.01, .05, .25, .5, .75, .95, .99]).T
        d["0 이하"] = [(df[c] <= 0).sum() for c in nums]
        d = d.reset_index().rename(columns={"index": "열"})
        print(d.round(1).to_markdown(index=False))

    # 날짜 열
    for c in DATE_COLS.get(name, []):
        s = df[c]
        days = pd.date_range(s.min().normalize(), s.max().normalize(), freq="D")
        per_day = s.dt.normalize().value_counts().reindex(days, fill_value=0)
        wd = s.dt.dayofweek.value_counts().sort_index()
        print(f"\n날짜 `{c}`")
        print(md(pd.DataFrame([{
            "최소": s.min(), "최대": s.max(),
            "미래 날짜(2026-11-01 이후)": int((s >= "2026-11-01").sum()),
            "행 0인 날": int((per_day == 0).sum()),
            "하루 최소/중앙/최대": f"{per_day.min()}/{int(per_day.median())}/{per_day.max()}",
            "요일 행 수(월~일)": "/".join(f"{v:,}" for v in wd.values),
        }])))

# ---------- 3. 파일 간 정합성 ----------
print("\n# 파일 간 관계와 정합성")
m, cu, o, oi, ev = (dfs[k] for k in FILES)
oc = o.merge(cu, on="customer_id", how="left").merge(m[["member_id", "signup_ts"]], on="member_id", how="left")

checks = []
checks.append(("주문 1건당 customer_id 1개 (customer_id 재사용 없음)",
               int(o["customer_id"].duplicated().sum()), "중복 customer_id 행"))
checks.append(("회원당 주문 수 (최소/중앙/최대)",
               "/".join(str(int(x)) for x in oc.groupby("member_id").size().agg(["min", "median", "max"])), "회원 5,343명 기준"))
checks.append(("가입 전에 한 주문", int((oc["order_ts"] < oc["signup_ts"]).sum()), "order_ts < signup_ts"))
checks.append(("FALL_FIRST 주문 중 9월 밖 주문",
               int(((o["campaign_code"] == "FALL_FIRST") & (o["order_ts"].dt.month != 9)).sum()), "행"))
checks.append(("order_items 없는 주문", int((~o["order_id"].isin(oi["order_id"])).sum()), "행"))
pc = oi.groupby("product_id")["category"].nunique()
checks.append(("카테고리가 2개 이상인 product_id", int((pc > 1).sum()), f"상품 {len(pc)}개 중"))
pp = oi[oi["qty"] > 0].groupby("product_id")["unit_price"].nunique()
checks.append(("단가가 2개 이상인 product_id", int((pp > 1).sum()), f"상품 {len(pp)}개 중 (가격 변동·할인 가능)"))
sm = ev.dropna(subset=["member_id"]).groupby("session_id")["member_id"].nunique()
checks.append(("member_id가 2개 이상인 세션", int((sm > 1).sum()), "세션"))
sc = ev.groupby("session_id")["channel"].nunique()
checks.append(("channel이 2개 이상인 세션", int((sc > 1).sum()), "세션"))
mixed = ev.groupby("session_id")["member_id"].agg(lambda s: s.isna().any() and s.notna().any())
checks.append(("비회원·회원 이벤트가 섞인 세션", int(mixed.sum()), "로그인 전후로 추정"))
checks.append(("purchase 이벤트 수 vs 주문 수", f"{(ev['event_type'] == 'purchase').sum():,} vs {len(o):,}", "C 취소 전표 1건 차이 추정"))
print(md(pd.DataFrame(checks, columns=["점검", "값", "비고"])))

# 세션 퍼널
first = ev.groupby(["session_id", "event_type"]).size().unstack(fill_value=0).gt(0).sum()
order = ["visit", "view_item", "add_to_cart", "begin_checkout", "purchase"]
f = pd.DataFrame({"단계": order, "세션 수": [int(first[k]) for k in order]})
f["visit 대비"] = (f["세션 수"] / f["세션 수"].iloc[0]).map("{:.1%}".format)
print("\n세션 퍼널 (해당 이벤트가 1번이라도 있는 세션)")
print(md(f))

# 수치 상관
pos = oi[oi["qty"] > 0]
print(f"\nqty와 unit_price 상관계수(qty>0): {pos['qty'].corr(pos['unit_price']):.3f}")

# ---------- 4. 눈에 띈 점 추가 확인 ----------
print("\n# 추가 확인")
ff = oc[oc["campaign_code"] == "FALL_FIRST"]
print("\nFALL_FIRST 주문의 월별 행 수와 날짜 범위")
print(md(ff.groupby(ff["order_ts"].dt.to_period("M").astype(str))["order_ts"]
         .agg(["count", "min", "max"]).reset_index().rename(columns={"order_ts": "월"})))

# FALL_FIRST가 그 회원의 첫 주문(취소 포함 전체 주문 기준)인지
oc_sorted = oc.sort_values("order_ts")
oc_sorted["회원 내 순번"] = oc_sorted.groupby("member_id").cumcount() + 1
ffs = oc_sorted[oc_sorted["campaign_code"] == "FALL_FIRST"]
print("\nFALL_FIRST 주문이 그 회원의 몇 번째 주문인가 (전체 주문 기준)")
print(md(ffs["회원 내 순번"].value_counts().sort_index().rename_axis("순번").reset_index(name="행 수")))
print("\nFALL_FIRST 주문의 status")
print(md(ffs["status"].value_counts().rename_axis("status").reset_index(name="행 수")))
print("\nFALL_FIRST 주문 회원의 가입 채널")
print(md(ffs.merge(m[["member_id", "signup_channel"]], on="member_id")["signup_channel"]
         .value_counts().rename_axis("signup_channel").reset_index(name="행 수")))

# 상품별 단가 변동 폭
g = oi[oi["qty"] > 0].groupby("product_id")["unit_price"]
spread = (g.max() / g.min() - 1)
print("\n상품별 단가 (최대/최소 - 1) 분포")
print(md(spread.describe(percentiles=[.5, .9]).round(3).rename_axis("통계").reset_index(name="값")))
# 단가가 시간에 따라 바뀌는지: 상품별 월 평균 단가의 변화
oim = oi[oi["qty"] > 0].merge(o[["order_id", "order_ts", "campaign_code"]], on="order_id")
oim["월"] = oim["order_ts"].dt.to_period("M").astype(str)
rel = oim["unit_price"] / oim.groupby("product_id")["unit_price"].transform("median")
print("\n상품 중앙 단가 대비 실제 단가 비율 (월별·캠페인별 평균)")
print(md(rel.groupby([oim["월"], oim["campaign_code"].fillna("(없음)")]).mean().round(3)
         .reset_index(name="평균 비율")))

# 단가 변동 폭이 25%를 넘는 상품의 단가별 행 수
odd = spread[spread > 0.26].index
for p in odd:
    rows = oi[oi["product_id"] == p].merge(o[["order_id", "status", "campaign_code"]], on="order_id")
    print(f"\n{p}: 단가별 행 수")
    print(md(rows.groupby(["unit_price", rows["campaign_code"].fillna("(없음)")])
             .agg(행_수=("qty", "size"), qty_합=("qty", "sum")).reset_index()))
