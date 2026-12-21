# 나만의 용돈 기입장

Python 3.10 이상 표준 라이브러리만 사용한 콘솔 가계부입니다. 외부 패키지를 설치할 필요가 없습니다.

## 실행

프로젝트 루트에서 다음 명령을 실행합니다.

```powershell
python -m budget_app --help
python -m budget_app add
python -m budget_app list --limit 20
```

`--data-dir`로 저장 폴더를 지정할 수 있습니다. 기본값은 `./data`입니다.

```powershell
python -m budget_app --data-dir C:\temp\budget list
python -m budget_app list --data-dir C:\temp\budget
```

모든 명령과 하위 명령은 `--help`를 지원합니다.

## 저장 파일

- `data/transactions.jsonl`: 거래 내역(JSON Lines, 한 줄에 한 거래)
- `data/categories.json`: 카테고리 목록(JSON 배열)
- `data/budgets.json`: 월/카테고리별 예산(JSON 객체)

데이터 폴더와 파일은 처음 실행할 때 자동 생성됩니다. 거래 내역은 임시 파일에 먼저 기록한 뒤 `os.replace()`로 원자적 교체하며, 카테고리와 예산도 임시 파일을 거쳐 저장합니다.

## 주요 명령

```powershell
python -m budget_app add
python -m budget_app list --limit 10
python -m budget_app search --from 2026-01-01 --to 2026-01-31 --category food --type expense --tag lunch
python -m budget_app summary --month 2026-01 --top 5
python -m budget_app budget set --month 2026-01 --category food --amount 300000
python -m budget_app budget status --month 2026-01
python -m budget_app category add --name snack
python -m budget_app category list
python -m budget_app category delete --name snack
python -m budget_app update --id TX-000001 --amount 18000 --memo 점심
python -m budget_app delete --id TX-000001
python -m budget_app import --file sample.csv
python -m budget_app export --file budget.csv
```

예산 사용 현황은 지출 합계를 예산과 비교하며, 남은 금액이 음수이면 `[경고: 초과]`를 표시합니다.

## update 방식

`update`는 옵션 방식으로 고정했습니다. `--id`는 필수이고 나머지 옵션은 변경할 항목만 지정합니다.

```powershell
python -m budget_app update --id TX-000001 --date 2026-01-20 --type expense --category food --amount 12000 --memo 수정메모 --tag lunch,meal
```

## CSV 스키마

UTF-8 인코딩을 사용하며 첫 줄은 헤더여야 합니다.

| 컬럼 | 필수 | 설명 |
|---|---|---|
| date | Y | `YYYY-MM-DD` |
| type | Y | `income` 또는 `expense` |
| category | Y | 등록된 카테고리명 |
| amount | Y | 양수 정수 |
| memo | N | 메모 문자열 |
| tags | N | 쉼표로 구분된 태그 |

예시:

```csv
date,type,category,amount,memo,tags
2026-01-15,expense,food,15000,점심,lunch,meal
2026-01-31,income,salary,500000,월급,
```

import는 거래 ID를 새로 발급하며 기존 내역을 덮어쓰지 않고 추가합니다.

## 오류와 종료 코드

- 정상 종료: `0`
- 일반 오류: `1`
- 사용자가 작업을 중단한 경우: `130`
- 오류 출력에는 원인과 해결 힌트를 표시하며 Python 스택트레이스는 표시하지 않습니다.
