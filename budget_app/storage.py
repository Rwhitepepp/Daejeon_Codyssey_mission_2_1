import json, os, tempfile
from pathlib import Path
from typing import Iterator
from .models import Transaction

DEFAULT_CATEGORIES = ["food", "transport", "rent", "salary", "etc"] #기본 카테고리 지정

class TransactionRepository:
    def __init__(self, data_dir: Path) -> None: