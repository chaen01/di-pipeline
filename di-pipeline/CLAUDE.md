# CLAUDE.md

이 저장소에서 작업할 때 지키는 규칙.

## 규칙

1. 답은 한국어로 한다.
2. 숫자로 답할 때는 코드를 실행해서 얻은 값만 쓰고, 그 코드를 `analysis/`에 저장한다.
3. 용어(고객, 유효 주문, 신규 고객 코호트, 30일 재구매, 순매출, 비교 대상 코호트)는 `input/context.md`의 공식 정의를 따른다.
4. 코드를 작성한 뒤에는 각 코드(파일과 주요 단계)가 무슨 역할을 하는지 설명한다.

## 실행 환경

- Python은 Anaconda로 설치되어 있지만 PATH에 없다. `python` 대신 전체 경로로 실행한다.
  - `C:\Users\chaee\anaconda3\python.exe` (Bash에서는 `/c/Users/chaee/anaconda3/python.exe`)
- pandas를 쓸 수 있다.
