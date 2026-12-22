class BudgetAppError(Exception):
   """모든 가계부 앱 오류 클래스"""
   def __init__(self, message: str, hint: str = "") -> None: #a = BudgetAppError()에서 a를 __init__의 self에 저장함.
      super().__init__(message) #super는 부모 클래스(Exception)를 가리킴. 여기서는 부모 클래스의 init 함수에 message를 넣고 실행.
      self.message = message
      self.hint = hint
