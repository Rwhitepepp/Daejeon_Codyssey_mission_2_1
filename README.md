# 콘솔 가계부

Python 3.10+ 표준 라이브러리로 만든 콘솔 가계부입니다. 기본 데이터 폴더는 `data/`이며 `--data-dir`로 변경할 수 있습니다.

## 파일 별 배정 기능

- `models.py`: `Transaction`과 `RecurringTransactionRule` 데이터 클래스로 거래와 반복 규칙의 데이터를 표현하고 JSON 딕셔너리로 변환합니다.
- `storage.py`: JSONL 거래 파일과 JSON 카테고리·예산·반복 규칙 파일의 저장 및 읽기를 담당합니다.
- `service.py`: 날짜·금액 검증과 거래, 검색, 요약, 예산, 카테고리, 반복 거래, CSV, 백업 기능을 제공합니다.
- `cli.py`: 명령줄 인자를 해석하고 서비스 결과를 콘솔에 표시합니다.
- `decorators.py`: CLI에서 예상 가능한 오류를 사용자 메시지와 종료 코드로 변환합니다.
- `exceptions.py`: 앱에서 사용자에게 알릴 오류와 해결 힌트를 담습니다.

CLI는 서비스 계층을 호출하고, 서비스 계층은 모델과 저장소를 사용합니다. 따라서 콘솔 입력·출력, 업무 규칙, 파일 입출력이 서로 분리됩니다.

### 데이터 모델의 책임

- `Transaction`은 실제로 발생해 거래 원장에 저장된 거래 한 건을 나타냅니다. 거래 ID, 날짜, 유형, 금액, 카테고리와 메모·태그를 가지며, 반복 규칙으로 생성된 거래라면 원본 규칙 ID도 보관합니다.
- `RecurringTransactionRule`은 시작 월 이후 매월 거래를 생성하기 위한 규칙을 나타냅니다. 반복 시작 월, 매월 실행일과 생성할 거래의 유형·금액·카테고리 및 메모·태그를 보관합니다.
- 구분 기준은 **실제 발생한 거래인가, 거래를 만들 규칙인가**입니다. 규칙 자체는 거래 원장 내역이 아니며, 요약 시 규칙에 따라 생성된 실제 거래는 `Transaction`으로 저장됩니다.

## 실행 예

| 명령어 | 설명 |
| --- | --- |
| `python -m budget_app category list` | `categories.json` 파일에 저장된 list 출력. |
| `python -m budget_app category add` | `categories.json`에 새로운 카테고리 추가. 기본값은 food, transport, rent, salary, etc 임. |
| `python -m budget_app category remove --name old-category` | 카테고리 이름(여기서는 old-category)를 `categories.json`에서 삭제함. |
| `python -m budget_app --data-dir my-empty-wallet add` | 지정한 폴더(여기서는 my-empty-wallet; 지정하지 않으면 data 폴더)에 `categories.json`(기본값 초기화)과 `transactions.jsonl`을 만들고 데이터를 저장함. |
| `python -m budget_app list --limit 20` | list로 호출할 때, 저장된 정보를 최대 20개까지만 보여줌. |
| `python -m budget_app search --from 2026-12-01 --to 2026-12-31 --type expense` | search는 조건에 따라 파일에 저장된 내역을 호출함. 여기서는 2026년의 12월 한달 간 거래 내역에서 지출을 검색 조건으로 함. |
| `python -m budget_app summary --month 2026-12` | 지정된 12월 기간동안 지출, 수입, 잔액을 보여줌. |
| `python -m budget_app budget set --month 2026-12 --amount 500000` | 월별 지출 목표를 설정함. |
| `python -m budget_app budget status --month 2026-12` | `budget set`으로 설정한 지출 목표와 실제 총지출의 차를 보여줌. |
| `python -m budget_app update --id TX-000001 --amount 12000` | 저장한 내역에서 id가 TX-000001인 내역의 금액을 12000으로 변경함. |
| `python -m budget_app delete --id TX-000001` | 해당 id의 거래 내역을 삭제함. |
| `python -m budget_app --data-dir my-data import --from my-empty-wallet.csv` | 지정한 csv 파일(여기서는 my-empty-wallet.csv)에 적힌 거래 내역을 지정 폴더(여기서는 my-data)의 `transactions.jsonl`파일에 저장함. |
| `python -m budget_app export --out december.csv --month 2026-12` | 2026년 12월 거래 내역만 뽑아 `december.csv` 파일로 저장함. |
| `python -m budget_app export --out range.csv --from 2026-12-01 --to 2026-12-31` | 지정한 기간(2026-12-01 ~ 2026-12-31)의 거래 내역을 뽑아 `range.csv` 파일로 저장함. |
| `python -m budget_app backup` | 현재 데이터 파일들을 묶어 `data/backups/` 폴더 아래에 ZIP 백업 파일로 저장함. |

명령은 `-help` 또는 `--help`로 옵션 설명을 표시합니다. 거래 수정은 옵션 방식으로 고정되어 있습니다. 예: `python -m budget_app update --id TX-000001 --amount 12000 #TX-000001의 데이터 amount를 12000으로 변경`.

저장 데이터는 명령 실행이 끝난 뒤에도 파일에 남습니다. 같은 데이터 폴더로 다시 실행하면 이전 거래를 조회할 수 있습니다. 예를 들어 첫 실행에서 거래를 추가한 다음 `python -m budget_app list`를 다시 실행하면 저장된 거래가 표시됩니다.

다른 저장 폴더를 쓰려면 각 명령 앞에 `--data-dir`을 지정합니다.

| 명령어 | 설명 |
| --- | --- |
| `python -m budget_app --data-dir my-data category list` | `--data-dir [파일 명]` 형태 문법 사용함. |

## 데이터 형식

- `transactions.jsonl`: 한 줄에 거래 한 건을 JSON 객체로 저장합니다. 거래를 줄 단위로 읽거나 추가하기 쉽고 스트리밍 순회 시 전체 파일을 메모리에 올리지 않습니다.
- `categories.json`, `budgets.json`: 카테고리 목록과 월별 예산을 JSON으로 저장합니다.
- `recurring.json`: 매월 반복 거래 규칙을 JSON으로 저장합니다.
- `backups/`: `backup` 명령이 시각을 포함한 ZIP 백업을 생성합니다. 백업에는 거래, 카테고리, 예산, 반복 규칙 파일이 들어갑니다.
- CSV 가져오기/내보내기: 다른 스프레드시트 프로그램과 교환하기 위한 형식입니다.

카테고리 파일이 없거나 비어 있으면 `food`, `transport`, `rent`, `salary`, `etc` 기본 목록으로 초기화합니다.

| column | required | description |
| --- | --- | --- |
| `date` | yes | `YYYY-MM-DD` |
| `type` | yes | `income` or `expense` |
| `category` | yes | 등록된 카테고리 |
| `amount` | yes | 양수 정수 |
| `memo` | no | 메모 문자열 |
| `tags` | no | 쉼표로 구분한 태그 문자열 |

CSV는 UTF-8으로 encoding하고 헤더 행을 사용합니다.

JSONL은 이 앱의 거래 원장으로 선택했습니다. 레코드가 독립된 줄이라 순차 추가와 스트리밍 읽기가 간단합니다. CSV는 사람이 스프레드시트에서 편집하기 편하지만 필드 안의 쉼표와 줄바꿈을 처리해야 하므로 교환용으로만 사용합니다.

CSV 가져오기는 유효한 행을 저장하고 잘못된 행은 건너뜁니다. 결과에 추가된 행 수와 오류가 난 CSV 행 번호 및 메시지를 보고합니다. 따라서 가져오기는 전체 파일 단위 원자적 작업이 아니며, 다시 가져오기 전에 이미 추가된 행을 확인해야 합니다.

CSV 내보내기는 월 또는 양 끝 날짜를 지정해야 합니다. `export --out file.csv --month YYYY-MM` 또는 `export --out file.csv --from YYYY-MM-DD --to YYYY-MM-DD` 형식을 사용합니다. 가져오기는 `import --from file.csv` 형식입니다. 두 작업 모두 UTF-8과 헤더가 있는 CSV를 사용합니다.

## 반복 거래(recurring)와 백업(backup)

월 반복 규칙은 `python -m budget_app recurring add --start-month 2026-12 --day 31 --type expense --category rent --amount 800000 --memo 월세`처럼 등록합니다. `summary --month YYYY-MM`을 실행하면 시작 월부터 해당 월의 반복 거래가 생성됩니다. 동일한 규칙이나 동일한 달의 거래가 이미 있으면 생성하지 않습니다. 해당 달의 마지막 일을 초과하는 경우(예를 들어 start-month를 2월로 설정하고 --day를 31로 설정)에는 그 달의 마지막 날로 자동 설정됩니다. 규칙은 `recurring list`로 확인하고 `recurring remove --id RC-000001`로 삭제합니다. 규칙을 삭제해도 이미 생성된 거래는 남습니다. 개별 생성 거래를 삭제해도 규칙이 유지되는 동안 해당 월 요약에서 다시 생성됩니다.

백업 기능이 사용하는 문법 `python -m budget_app backup`은 `data/backups/budget_backup_<시각>.zip` 형식의 새 백업을 만듭니다. 다른 저장 위치를 쓰는 경우 `--data-dir`을 사용하여 폴더 위치를 지정하면 그 위치 아래에 백업됩니다.

## 저장 안전성과 복구

거래 파일을 수정하거나 삭제하는 등 파일 내용 전체를 교체할 때, 기존 파일을 `transactions.jsonl.bak`에 보관한 뒤 임시 파일을 교체합니다. 동시 거래 저장은 잠금 파일로 순차적으로 처리하며, 수정·삭제 시 읽어온 원본과 기존 파일 내용이 다르면 충돌 오류를 내고 변경 사항을 덮어쓰지 않습니다.

백업을 복구하려면 앱 실행을 멈춘 뒤 `transactions.jsonl.bak`을 `transactions.jsonl`로 복사하여야 합니다. 복구 전 현재 파일도 별도 위치에 보관하는 것을 권장합니다. 백업은 거래 파일 전체를 교체하는 경우에 생성되며, 추가 작업마다 매번 백업이 생성되지 않습니다.

## 스트리밍과 규모

TransactionRepository.iter_all()은 파일을 한 줄씩 읽고 yield합니다. list와 search는 날짜·ID 순(또는 최신순)을 유지하기 위해 최대 1,000건 단위로 나누어 정렬한 임시 파일들을 병합하므로 전체 거래를 메모리에 올리지 않습니다. 수정·삭제는 안전한 전체 파일 교체를 위해 현재 거래 목록을 메모리에 적재합니다. 거래량이 커지면 날짜/카테고리 색인이나 SQLite 같은 데이터베이스 도입을 검토할 수 있습니다.

## 타입 힌트

`Transaction.amount: int`처럼 타입을 표시하면 편집기와 정적 분석 도구가 잘못된 인자나 반환값을 더 일찍 찾아내는 데 도움이 됩니다. 예를 들어 `add_transaction(..., amount: str | int, ...) -> Transaction`은 CLI 문자열 입력과 내부 정수 입력을 허용하면서 반환값을 거래 객체로 제한한다는 점을 명시합니다. 타입 힌트 자체가 런타임 입력 검증을 대신하지는 않으므로 서비스에서 별도로 값을 검증합니다.
