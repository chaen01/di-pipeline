"""input/data/의 CSV마다 행·열 개수, 컬럼명, 데이터 유형, 결측치, 한 행의 단위(키 유일성)를 출력한다.

실행: C:\\Users\\chaee\\anaconda3\\python.exe analysis/schema_overview.py
"""
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parents[1] / "input" / "data"

# 한 행을 구분하는 키 후보 (input/data/README.md의 '한 행' 설명 기준)
GRAIN_KEYS = {
    "members": ["member_id"],
    "customers": ["customer_id"],
    "orders": ["order_id"],
    "order_items": ["order_id", "product_id"],
    "events": ["session_id", "event_ts", "event_type"],
}
TIME_COLS = {"signup_ts", "order_ts", "event_ts"}


def role(col, s):
    """열을 분석 역할로 분류한다."""
    if col in TIME_COLS:
        return "날짜·시각"
    if col.endswith("_id"):
        return "ID"
    if pd.api.types.is_numeric_dtype(s):
        return "수치"
    return "범주"


summary = []
for path in sorted(DATA.glob("*.csv")):
    name = path.stem
    raw = pd.read_csv(path)                      # pandas가 자동 추론한 유형
    for c in TIME_COLS & set(raw.columns):       # 날짜로 읽히는지 확인
        raw[c] = pd.to_datetime(raw[c], format="mixed")
    n_rows, n_cols = raw.shape

    print(f"\n## {name}.csv — {n_rows:,}행 × {n_cols}열")
    rows = []
    for c in raw.columns:
        s = raw[c]
        nulls = int(s.isna().sum())
        rows.append({
            "컬럼": c,
            "pandas 유형": str(s.dtype),
            "역할": role(c, s),
            "결측 수": f"{nulls:,}",
            "결측률": f"{nulls / n_rows:.1%}",
            "고유 값 수": f"{s.nunique():,}",
            "예시": s.dropna().iloc[0],
        })
    print(pd.DataFrame(rows).to_markdown(index=False))

    key = GRAIN_KEYS[name]
    dup = int(raw.duplicated(subset=key).sum())
    print(f"\n키 {' + '.join(key)} 중복: {dup:,}행 / 완전 중복 행: {int(raw.duplicated().sum()):,}행")
    summary.append({
        "파일": f"{name}.csv", "행": f"{n_rows:,}", "열": n_cols,
        "결측 있는 열": ", ".join(c for c in raw.columns if raw[c].isna().any()) or "없음",
        "키": " + ".join(key), "키 중복": dup,
    })

print("\n## 요약")
print(pd.DataFrame(summary).to_markdown(index=False))
