import csv
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Iterator
from .exceptions import BudgetAppError
from .models import Transaction
from .storage import TransactionRepository, CategoryStore, BudgetStore

class BudgetService:
    def __init__(self, data_dir: Path) -> None: