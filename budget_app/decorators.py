import functools, sys #functools와 sys가 무슨 라이브러리야
from typing import Callable, Any #typing 라이브러리에서 Callable과 Any 불러옴.
from .exceptions import BudgetAppError #.exceptions는 exceptions.py 파일. 그 파일에서 정의한 클래스를 불러옴.

def handle_cli_errors(func: Callable[..., Any]) -> Callable[..., Any]: #...은 Any와 같지만, 받는 값 개수가 여러개. Callable은 f(x) = y의 y 자리에 함수가 온다는 선언. 함수 출력이 함수가 될 것이라는 의미인가.
   """except 잡고 원인 및 힌트만 출력 + exit code 반환"""
   @functools.wraps(func) #functools의 wraps(func) 함수를 불러옴. wraps(func)은 func에게 따로 색인을 추가함. 에러 로그가 읽기 위한 용도.
   def wrapper(*args: Any, **kwargs: Any) -> int: #warpper는 
      try:
         result = func
      