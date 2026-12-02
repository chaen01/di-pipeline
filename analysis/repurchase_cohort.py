"""신규 고객 코호트별 30일 재구매율을 구하고, 9월 코호트가 8월보다 낮은 이유를 분해한다.

용어는 모두 input/context.md의 공식 정의를 따른다.
- 고객: member_id
- 유효 주문: canceled, C 취소 전표, 취소 전표가 상쇄한 원 주문을 뺀 주문
- 신규 고객 코호트: 첫 유효 주문을 한 달
- 30일 재구매: 첫 유효 주문 시각 < t <= 첫 유효 주문 시각 + 30일 에 유효 주문 1건 이상
- 순매출: 유효 주문의 qty * unit_price 합
- 비교 대상 코호트: 데이터 마지막 날까지 30일 관찰이 끝난 코호트

실행: C:\\Users\\chaee\\anaconda3\\python.exe analysis/repurchase_cohort.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

sys.stdout.reconfigure(encoding="utf-8")
DATA = Path(__file__).resolve().parents[1] / "input" / "data"
DATA_END = pd.Timestamp("2026-11-01")  # 데이터 기간 2026-06-01 ~ 2026-10-31 의 끝(배타)
WINDOW = pd.Timedelta(days=30)


def md(df, **kw):
    return df.to_markdown(index=False, **kw)


def ztest(x1, n1, x2, n2):
    """두 비율 차이의 z 검정 (양측 p값)."""
    p = (x1 + x2) / (n1 + n2)
    se = np.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    z = (x1 / n1 - x2 / n2) / se
    return z, 2 * (1 - norm.cdf(abs(z)))


# ---------- 1. 읽기 ----------
orders = pd.read_csv(DATA / "orders.csv", dtype=str)
orders["order_ts"] = pd.to_datetime(orders["order_ts"], format="mixed")
customers = pd.read_csv(DATA / "customers.csv", dtype=str)
members = pd.read_csv(DATA / "members.csv", dtype=str)
members["signup_ts"] = pd.to_datetime(members["signup_ts"], format="mixed")
items = pd.read_csv(DATA / "order_items.csv", dtype={"order_id": str, "product_id": str})

# ---------- 2. 유효 주문 ----------
canceled = orders["status"] == "canceled"
slip = orders["order_id"].str.startswith("C")
offset = orders["order_id"].isin(orders.loc[slip, "ref_order_id"])
orders["is_valid"] = ~(canceled | slip | offset)

orders = orders.merge(customers, on="customer_id", how="left")  # 고객 = member_id
assert orders["member_id"].notna().all()

items["amount"] = items["qty"] * items["unit_price"]
order_amt = items.groupby("order_id")["amount"].sum()
orders["amount"] = orders["order_id"].map(order_amt).fillna(0)

valid = orders[orders["is_valid"]].sort_values("order_ts").copy()
print("## 전처리")
print(md(pd.DataFrame([
    ("전체 주문", len(orders)),
    ("① canceled", int(canceled.sum())),
    ("② C 취소 전표", int(slip.sum())),
    ("③ 상쇄된 원 주문", int(offset.sum())),
    ("유효 주문", len(valid)),
    ("유효 주문이 있는 회원(고객)", valid["member_id"].nunique()),
], columns=["항목", "값"])))

# ---------- 3. 코호트와 30일 재구매 ----------
first = valid.groupby("member_id").first()[["order_id", "order_ts", "campaign_code", "amount"]]
first.columns = ["first_order", "first_ts", "first_campaign", "first_amount"]
first["cohort"] = first["first_ts"].dt.strftime("%Y-%m")

v = valid.merge(first[["first_order", "first_ts"]], left_on="member_id", right_index=True)
in_win = (v["order_ts"] > v["first_ts"]) & (v["order_ts"] <= v["first_ts"] + WINDOW)
win = v[in_win]
first["repurchase"] = first.index.isin(win["member_id"])
first["repeat_orders_30d"] = win.groupby("member_id").size().reindex(first.index, fill_value=0)
first["repeat_amount_30d"] = win.groupby("member_id")["amount"].sum().reindex(first.index, fill_value=0)
first["days_to_2nd"] = (win.groupby("member_id")["order_ts"].min() - first["first_ts"]).dt.total_seconds() / 86400

first = first.join(members.set_index("member_id")[["signup_ts", "signup_channel", "region"]])
first["fall_first"] = first["first_campaign"].eq("FALL_FIRST")
first["days_signup_to_first"] = (first["first_ts"] - first["signup_ts"]).dt.total_seconds() / 86400

# 비교 대상: 코호트 안의 모든 고객이 30일 관찰을 마친 달
obs_end = first.groupby("cohort")["first_ts"].max() + WINDOW
comparable = obs_end[obs_end <= DATA_END].index.tolist()

print("\n## 코호트별 30일 재구매율")
print("분모 = 그 달에 첫 유효 주문을 한 회원 수, 분자 = 그중 30일 안에 유효 주문을 1건 이상 더 한 회원 수\n")
t = first.groupby("cohort").agg(
    신규고객=("repurchase", "size"), 재구매고객=("repurchase", "sum"),
    FALL_FIRST_고객=("fall_first", "sum"),
    첫주문_평균순매출=("first_amount", "mean"),
    재구매_30일_평균순매출=("repeat_amount_30d", "mean"),
).reset_index()
t["재구매율"] = (t["재구매고객"] / t["신규고객"]).map("{:.1%}".format)
t["FALL_FIRST 비중"] = (t["FALL_FIRST_고객"] / t["신규고객"]).map("{:.1%}".format)
t["관찰 종료"] = t["cohort"].map(obs_end).dt.strftime("%Y-%m-%d")
t["비교 대상"] = t["cohort"].isin(comparable).map({True: "O", False: "X (관찰 미완료)"})
print(md(t[["cohort", "신규고객", "재구매고객", "재구매율", "FALL_FIRST_고객", "FALL_FIRST 비중",
            "첫주문_평균순매출", "재구매_30일_평균순매출", "관찰 종료", "비교 대상"]].round(0)))

aug = first[first["cohort"] == "2026-08"]
sep = first[first["cohort"] == "2026-09"]
z, p = ztest(sep["repurchase"].sum(), len(sep), aug["repurchase"].sum(), len(aug))
print(f"\n9월 vs 8월 재구매율 차이: {sep['repurchase'].mean() - aug['repurchase'].mean():+.1%}p, z={z:.2f}, p={p:.4f}")

# ---------- 4. 원인 분해 ----------
comp = first[first["cohort"].isin(comparable)]


def rate_table(df, by):
    g = df.groupby(by)["repurchase"].agg(["size", "sum", "mean"]).reset_index()
    g.columns = list(g.columns[:-3]) + ["고객", "재구매", "재구매율"]
    g["재구매율"] = g["재구매율"].map("{:.1%}".format)
    return g


print("\n## 원인 1: 9월 코호트를 FALL_FIRST 여부로 나누면")
print(md(rate_table(sep, "fall_first")))
non_ff_sep = sep[~sep["fall_first"]]
z, p = ztest(non_ff_sep["repurchase"].sum(), len(non_ff_sep), aug["repurchase"].sum(), len(aug))
print(f"9월 비캠페인 고객 vs 8월 전체: {non_ff_sep['repurchase'].mean() - aug['repurchase'].mean():+.1%}p, p={p:.4f}")
ff = sep[sep["fall_first"]]
z, p = ztest(ff["repurchase"].sum(), len(ff), non_ff_sep["repurchase"].sum(), len(non_ff_sep))
print(f"9월 FALL_FIRST vs 9월 비캠페인: {ff['repurchase'].mean() - non_ff_sep['repurchase'].mean():+.1%}p, p={p:.4g}")

print("\n## 원인 2: 가입 채널 × 코호트 재구매율 (비교 대상 코호트)")
ch = comp.groupby(["signup_channel", "cohort"])["repurchase"].agg(["size", "mean"])
piv_rate = ch["mean"].unstack().map("{:.1%}".format)
piv_n = ch["size"].unstack()
print("재구매율")
print(piv_rate.reset_index().to_markdown(index=False))
print("\n고객 수")
print(piv_n.reset_index().to_markdown(index=False))

print("\n## 원인 3: 9월 social_ad 고객을 캠페인 여부로 나누면")
print(md(rate_table(sep[sep["signup_channel"] == "social_ad"], "fall_first")))
pre = comp[(comp["cohort"] < "2026-09") & (comp["signup_channel"] == "social_ad")]
print(f"6~8월 social_ad 고객 재구매율: {pre['repurchase'].mean():.1%} (n={len(pre):,})")

print("\n## 원인 4: 구성 효과 분해 (9월을 8월 구성으로 맞추면)")
# 세그먼트 = 가입 채널 + FALL_FIRST 여부
seg = lambda df: df["signup_channel"] + np.where(df["fall_first"], "+FALL_FIRST", "")
aug_s, sep_s = aug.assign(seg=seg(aug)), sep.assign(seg=seg(sep))
a = aug_s.groupby("seg")["repurchase"].agg(["size", "mean"])
s = sep_s.groupby("seg")["repurchase"].agg(["size", "mean"])
dec = pd.concat({"8월": a, "9월": s}, axis=1)
dec.columns = ["8월 고객", "8월 재구매율", "9월 고객", "9월 재구매율"]
dec["8월 비중"] = dec["8월 고객"] / dec["8월 고객"].sum()
dec["9월 비중"] = dec["9월 고객"] / dec["9월 고객"].sum()
show = dec.reset_index().rename(columns={"seg": "세그먼트"})
for c in ["8월 재구매율", "9월 재구매율", "8월 비중", "9월 비중"]:
    show[c] = show[c].map(lambda x: "-" if pd.isna(x) else f"{x:.1%}")
print(md(show))
# 기존 세그먼트(8월에도 있는 것)만으로 9월 비캠페인 고객의 재구매율을 8월 구성 비중으로 재가중
common = a.index
sep_nonff = sep_s[~sep_s["fall_first"]].groupby("seg")["repurchase"].mean().reindex(common)
std_rate = (sep_nonff * dec.loc[common, "8월 비중"]).sum()
print(f"\n8월 실제 재구매율: {aug['repurchase'].mean():.1%}")
print(f"9월 실제 재구매율: {sep['repurchase'].mean():.1%}")
print(f"9월 비캠페인 고객을 8월 채널 구성으로 재가중: {std_rate:.1%}")
print(f"9월에서 FALL_FIRST 고객을 뺀 재구매율: {non_ff_sep['repurchase'].mean():.1%}")

print("\n## 원인 5: FALL_FIRST 고객의 첫 주문 행태 (9월 코호트)")
beh = sep.groupby("fall_first").agg(
    고객=("repurchase", "size"),
    가입후_첫주문_중앙일수=("days_signup_to_first", "median"),
    가입당일_첫주문_비율=("days_signup_to_first", lambda x: (x < 1).mean()),
    첫주문_평균순매출=("first_amount", "mean"),
    재구매자_2번째주문까지_중앙일수=("days_to_2nd", "median"),
    고객당_30일_재구매순매출=("repeat_amount_30d", "mean"),
).reset_index()
beh["가입당일_첫주문_비율"] = beh["가입당일_첫주문_비율"].map("{:.1%}".format)
print(md(beh.round(1)))

# 첫 주문 카테고리 (주된 카테고리 = 첫 주문에서 금액이 가장 큰 카테고리)
fi = items[items["order_id"].isin(sep["first_order"])].merge(
    sep.reset_index()[["first_order", "fall_first"]], left_on="order_id", right_on="first_order")
cat = fi.groupby(["fall_first", "category"])["amount"].sum().groupby(level=0).transform(lambda x: x / x.sum())
print("\n9월 첫 주문의 카테고리별 금액 비중")
print(cat.unstack().map("{:.1%}".format).reset_index().to_markdown(index=False))

print("\n## 원인 6: 30일 관찰 창이 10월에 걸리는지 (계절성 점검)")
print("비캠페인 고객의 첫 주문 '주(week)' 별 재구매율 - 8월 말~9월 초 사이 급변 여부")
nonff = comp[~comp["fall_first"]].copy()
nonff["반월"] = nonff["first_ts"].dt.strftime("%Y-%m") + np.where(nonff["first_ts"].dt.day <= 15, " 전반", " 후반")
print(md(rate_table(nonff, "반월")))

print("\n## 순매출 관점 (비교 대상 코호트, 고객 1인당 원)")
rev = comp.groupby(["cohort", "fall_first"]).agg(
    고객=("repurchase", "size"), 첫주문=("first_amount", "mean"), 재구매30일=("repeat_amount_30d", "mean"))
rev["합계"] = rev["첫주문"] + rev["재구매30일"]
print(md(rev.round(0).reset_index()))

print("\n## 검증")
print(f"코호트 고객 합계 = 유효 주문 회원 수: {len(first):,} = {valid['member_id'].nunique():,}")
print(f"첫 주문과 같은 시각의 다른 유효 주문(동시 주문): {int((v['order_ts'] == v['first_ts']).sum() - len(first))}")
print(f"재구매 판정에 30일 경계 정확히 걸린 주문: {int((v['order_ts'] == v['first_ts'] + WINDOW).sum())}")
print(f"FALL_FIRST 첫 유효 주문 중 9월 밖: {int((first['fall_first'] & (first['cohort'] != '2026-09')).sum())}")
print(f"FALL_FIRST 주문이 있지만 첫 유효 주문은 아닌 회원: "
      f"{int(orders.loc[orders['campaign_code'].eq('FALL_FIRST'), 'member_id'].isin(first[~first['fall_first']].index).sum())}")

# ---------- 5. 추가 검정 ----------
print("\n## 추가 1: FALL_FIRST 고객 vs 캠페인 전 social_ad 고객")
z, p = ztest(ff["repurchase"].sum(), len(ff), pre["repurchase"].sum(), len(pre))
print(f"9월 FALL_FIRST {ff['repurchase'].mean():.1%} (n={len(ff):,}) vs 6~8월 social_ad {pre['repurchase'].mean():.1%} "
      f"(n={len(pre):,}): {ff['repurchase'].mean() - pre['repurchase'].mean():+.1%}p, p={p:.3f}")
soc9 = sep[(sep["signup_channel"] == "social_ad") & ~sep["fall_first"]]
z, p = ztest(ff["repurchase"].sum(), len(ff), soc9["repurchase"].sum(), len(soc9))
print(f"9월 FALL_FIRST vs 9월 비캠페인 social_ad {soc9['repurchase'].mean():.1%} (n={len(soc9)}): p={p:.3f}")
nonsoc = comp[comp["signup_channel"] != "social_ad"]
print(f"비교 대상 코호트의 social_ad 외 채널 재구매율: {nonsoc['repurchase'].mean():.1%} (n={len(nonsoc):,}), "
      f"social_ad 전체(캠페인 포함): {comp.loc[comp['signup_channel'] == 'social_ad', 'repurchase'].mean():.1%}")

print("\n## 추가 2: 9월 비캠페인 고객의 전반·후반 차이 - 재구매가 일어난 날짜별")
# 재구매 창의 앞 15일 / 뒤 15일 재구매율을 반월별로 비교해, 특정 달력 기간 효과인지 본다
w2 = win.merge(first[["first_ts"]], left_on="member_id", right_index=True, suffixes=("", "_f"))
w2["d"] = (w2["order_ts"] - w2["first_ts"]).dt.total_seconds() / 86400
early = w2[w2["d"] <= 15].groupby("member_id").size()
nonff["재구매_15일내"] = nonff.index.isin(early.index)
r = nonff.groupby("반월").agg(고객=("repurchase", "size"), 재구매율_30일=("repurchase", "mean"),
                             재구매율_15일=("재구매_15일내", "mean")).reset_index()
for c in ["재구매율_30일", "재구매율_15일"]:
    r[c] = r[c].map("{:.1%}".format)
print(md(r))
# 재구매 주문이 일어난 날짜(달력)별 분포: 비캠페인 9월 코호트
sep_nf_ids = sep[~sep["fall_first"]].index
rep_dates = win[win["member_id"].isin(sep_nf_ids)]["order_ts"].dt.strftime("%Y-%m") + \
    np.where(win[win["member_id"].isin(sep_nf_ids)]["order_ts"].dt.day <= 15, " 전반", " 후반")
print("\n9월 비캠페인 고객의 재구매 주문이 일어난 시기")
print(md(rep_dates.value_counts().sort_index().rename_axis("시기").reset_index(name="재구매 주문")))
# 전체 유효 주문 중 '첫 주문이 아닌 주문'의 반월별 수 (재방문 수요의 달력 추이)
valid["반월"] = valid["order_ts"].dt.strftime("%Y-%m") + np.where(valid["order_ts"].dt.day <= 15, " 전반", " 후반")
valid["is_first"] = valid["order_id"].isin(first["first_order"])
print("\n반월별 유효 주문 중 재주문(첫 주문 아님) 수")
print(md(valid[~valid["is_first"]].groupby("반월").size().rename_axis("반월").reset_index(name="재주문 수")))

# ---------- 6. answer.md에 쓴 파생 수치 ----------
print("\n## answer.md 파생 수치")
print("6~9월 채널별 고객 수:", comp["signup_channel"].value_counts().to_dict())
soc = comp[comp["signup_channel"] == "social_ad"].groupby("cohort").size()
print(f"9월 social_ad 신규 고객 / 8월: {soc['2026-09']} / {soc['2026-08']} = {soc['2026-09'] / soc['2026-08']:.1f}배")
signup_m = members["signup_ts"].dt.strftime("%Y-%m").value_counts()
print(f"가입자 9월 / 8월: {signup_m['2026-09']} / {signup_m['2026-08']} = {signup_m['2026-09'] / signup_m['2026-08']:.2f}배")
r9 = rev.loc[("2026-09", True), "합계"] / rev.loc[("2026-09", False), "합계"]
print(f"FALL_FIRST 1인당 30일 순매출 / 9월 비캠페인: {r9:.1%}")
