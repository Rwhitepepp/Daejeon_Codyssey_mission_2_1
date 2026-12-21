# 나만의 용돈 기입장

Python 3.10 이상 표준 라이브러리만 사용하는 콘솔 가계부입니다. 별도 패키지를 설치하지 않습니다.

## 실행

프로젝트 루트(`budget_app` 폴더의 상위 폴더)에서 실행합니다.

```powershell
python -m budget_app --help
python -m budget_app add
python -m budget_app list --limit 20
```

각 명령과 하위 명령에 `--help`를 붙이면 사용 가능한 옵션을 확인할 수 있습니다.

```powershell
python -m budget_app search --help
python -m budget_app category --help
```

데이터 폴더 기본값은 `./data`입니다. 다른 폴더를 사용할 때는 전역 옵션 또는 명령 옵션으로 지정합니다.

```powershell
python -m budget_app --data-dir C:\temp\budget list
python -m budget_app list --data-dir C:\temp\budget
```

## 저장 파일

데이터 폴더는 처음 실행할 때 자동 생성됩니다.

- `transactions.jsonl`: 거래 내역, 한 줄에 하나의 JSON 거래 데이터
- `categories.json`: 카테고리 문자열의 JSON 배열
- `budgets.json`: 월별 예산 금액을 담은 JSON 객체
- `backups/<타임스탬프>/`: `backup` 실행 시 만들어지는 백업

거래 수정·삭제와 JSON 저장은 같은 폴더의 임시 파일에 먼저 쓴 뒤 `os.replace()`로 교체합니다.

## 주요 명령

### 거래 내역

```powershell
# 대화형으로 거래 추가
python -m budget_app add

# 거래 목록. 최신 거래부터 스트리밍 출력하며 기본 최대 20건
python -m budget_app list --limit 10

# 기간, 카테고리, 유형, 검색어, 태그로 검색
python -m budget_app search --from 2026-01-01 --to 2026-01-31 --category food --type expense --q 점심 --tag meal

# 옵션 방식 수정: --id 필수, 나머지는 바꿀 항목만 지정
python -m budget_app update --id TX-000001 --amount 18000 --memo 점심
python -m budget_app update --id TX-000001 --date 2026-01-20 --type expense --category food --tags lunch,meal

# 거래 삭제
python -m budget_app delete --id TX-000001
```

존재하지 않는 거래 ID를 수정 또는 삭제하면 오류 원인과 해결 힌트를 표시합니다. `--tags ""`를 지정하면 기존 태그를 비웁니다.

### 월별 요약과 예산

```powershell
# 월 예산 설정
python -m budget_app budget set --month 2026-01 --amount 300000

# 총수입, 총지출, 잔액, 예산 사용률, 지출 TOP N
python -m budget_app summary --month 2026-01 --top 5

# 예산 설정과 사용 현황 조회
python -m budget_app budget show --month 2026-01
```

요약은 예산과 월 지출을 비교하고 예산 초과 시 경고를 표시합니다. 해당 월 거래가 없으면 `데이터 없음`을 출력합니다.

### 카테고리

```powershell
python -m budget_app category add --name snack
python -m budget_app category list
python -m budget_app category remove --name snack
```

거래 내역에서 사용 중인 카테고리는 삭제할 수 없습니다. 해당 거래의 카테고리를 변경하거나 거래를 삭제한 다음 제거하세요.

### 백업

```powershell
python -m budget_app backup
```

현재 `transactions.jsonl`, `categories.json`, `budgets.json`을 `data/backups/<타임스탬프>/`에 복사합니다.

## CSV 가져오기와 내보내기

CSV는 UTF-8 인코딩, 헤더 포함, 다음 고정 열 순서를 사용합니다.

| 컬럼 | 필수 | 설명 |
|---|---|---|
| `date` | 예 | `YYYY-MM-DD` |
| `type` | 예 | `income` 또는 `expense` |
| `category` | 예 | 등록된 카테고리 |
| `amount` | 예 | 양의 정수 |
| `memo` | 예 | 메모 문자열. 비워둘 수 있음 |
| `tags` | 예 | 쉼표로 구분한 태그 문자열. 비워둘 수 있음 |

```csv
date,type,category,amount,memo,tags
2026-01-15,expense,food,15000,점심,"lunch,meal"
2026-01-31,income,salary,500000,월급,
```

가져오기는 `--from`에 CSV 경로를 지정합니다. 정상 등록 건수와 유효하지 않아 건너뛴 건수를 각각 출력합니다. 가져온 거래에는 새 ID를 발급하며 기존 내역에 추가합니다.

```powershell
python -m budget_app import --from sample.csv
```

내보내기는 `--out`과 함께 월 또는 시작일·종료일 범위를 반드시 지정합니다.

```powershell
python -m budget_app export --out january.csv --month 2026-01
python -m budget_app export --out period.csv --from 2026-01-01 --to 2026-01-31
```

## 오류와 종료 코드

- 성공적으로 실행: 종료 코드 `0`
- 입력, 데이터 또는 실행 오류: 종료 코드 `1` (오류 내용과 `[힌트]` 출력)
- 사용자 중단: 종료 코드 `130`

오류가 발생해도 스택트레이스 대신 `[오류]` 원인과 `[힌트]` 해결 방법을 표시합니다.
