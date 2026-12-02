"""2026년 9월 주문 수를 전체 행 기준과 유효 주문 기준으로 센다.

유효 주문의 정의는 input/context.md를 따른다.
"""
import sys
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")  # Windows 콘솔에서도 한글이 깨지지 않게

# 이 스크립트 위치(analysis/)에서 한 단계 위로 올라가 원본 데이터를 찾는다
ORDERS = Path(__file__).resolve().parent.parent / "input" / "data" / "orders.csv"
MONTH = "2026-09"

orders = pd.read_csv(ORDERS, dtype=str)
orders["order_ts"] = pd.to_datetime(orders["order_ts"], format="mixed")

# 유효 주문 판정은 전체 주문을 보고 한다 (취소 전표와 원 주문이 다른 달에 있을 수 있으므로)
canceled = orders["status"] == "canceled"                                      # ① 취소 상태
cancel_slip = orders["order_id"].str.startswith("C")                           # ② 취소 전표
offset = orders["order_id"].isin(orders.loc[cancel_slip, "ref_order_id"])      # ③ 취소 전표가 상쇄한 원 주문
orders["is_valid"] = ~(canceled | cancel_slip | offset)

# 주문 시각이 속한 달로 9월 주문만 고른다
sep = orders[orders["order_ts"].dt.strftime("%Y-%m") == MONTH]

print(f"{MONTH} 주문 행 전체: {len(sep):,}")
print(f"  ① status=canceled: {canceled[sep.index].sum():,}")
print(f"  ② 취소 전표(C로 시작): {cancel_slip[sep.index].sum():,}")
print(f"  ③ 취소 전표가 상쇄한 원 주문: {offset[sep.index].sum():,}")
print(f"{MONTH} 유효 주문: {sep['is_valid'].sum():,}")
