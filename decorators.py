import functools
import sys
from typing import Callable, Any

from .exceptions import BudgetAppError


def handle_cli_errors(func: Callable[..., Any]) -> Callable[..., int]:
    """Convert application errors into concise stderr output and exit codes."""

    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> int:
        try:
            result = func(*args, **kwargs)
            return 0 if result is None else int(result)
        except BudgetAppError as exc:
            print(f"[오류] {exc.message}", file=sys.stderr)
            if exc.hint:
                print(f"[힌트] {exc.hint}", file=sys.stderr)
            return 1
        except KeyboardInterrupt:
            print("\n[중단] 사용자에 의해 작업이 취소되었습니다.", file=sys.stderr)
            return 130
        except Exception as exc:
            print(f"[오류] 예상치 못한 문제가 발생했습니다: {exc}", file=sys.stderr)
            print("[힌트] 입력값이나 데이터 파일 상태를 확인해주세요.", file=sys.stderr)
            return 1

    return wrapper