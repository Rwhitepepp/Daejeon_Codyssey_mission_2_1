import functools, sys #functools가 무슨 라이브러리야. sys는 system으로 보통 터미널과 상호작용하는 용도.
from typing import Callable, Any #typing 라이브러리에서 Callable과 Any 불러옴.
from .exceptions import BudgetAppError #.exceptions는 exceptions.py 파일. 그 파일에서 정의한 클래스를 불러옴.

def handle_cli_errors(func: Callable[..., Any]) -> Callable[..., Any]: #...은 Any와 같지만, 받는 값 개수가 여러개. Callable은 f(x) = y의 y 자리에 함수가 온다는 선언. 함수 출력이 함수가 될 것이라는 의미인가.
   """except 잡고 원인 및 힌트만 출력 + exit code 반환"""
   @functools.wraps(func) #functools의 wraps(func) 함수를 불러옴. wraps(func)은 func에게 따로 색인을 추가함. 에러 로그가 읽기 위한 용도.
   def wrapper(*args: Any, **kwargs: Any) -> int: #warpper는 에러 발생 시 어떤 코드에 에러가 있는지 읽기 위해 색인을 붙임.
      try:
         result = func(*args, **kwargs) #로그에서 오류 발생 파트 확인 용 색인.
         return 0 if result is None else int(result) #result가 없으면 종료, 있으면 int로 반환.
      except BudgetAppError as e: #이전 catch처럼 try 오류 발생시 except로 점프하고 그 에러에 e라는 색인 추가.
         print(f"오류: {e.message}", file=sys.stderr) #정상 출력(standard out)과 구분토록 하는 에러 메세지는 표준 에러(standard error) 채널로 출력.
         if e.hint:
            print(f"[힌트] {e.hint}", file=sys.stderr) #[힌트] {e.hint에 대응하는 것} 출력.
         return 1 #오류 발생 출력을 터미널에 하고 return 0.
      except KeyboardInterrupt: #오류가 아닌 사용자로 인한 코드 종료 시.
         print("\n[중단] 사용자에 의하여 작업이 종료되었습니다.", file=sys.stderr)
         return 130 #사용자로 인해 종료되었다는 의미의 return 0
      except Exception as e: #코드로 인한 오류 발생 시.
         print(f"\n[오류] 예상치 못한 문제가 발생했습니다: {e}", file=sys.stderr)
         print("[힌트] 입력값이나 데이터 파일 상태를 확인하세요.", file=sys.stderr)
         return 1
   return wrapper #handle 함수의 반환값을 wrapper로 정의.

