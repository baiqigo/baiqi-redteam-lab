"""Multidimensional execution budgets."""
from __future__ import annotations

from dataclasses import asdict

from .contracts import BudgetLimit


class BudgetExceeded(RuntimeError):
    def __init__(self, dimension: str) -> None:
        super().__init__(f"budget exhausted: {dimension}")
        self.dimension = dimension


class BudgetLedger:
    def __init__(self, limit: BudgetLimit, used: BudgetLimit | None = None) -> None:
        self.limit = limit
        self.used = used or BudgetLimit()

    def debit(self, debit: BudgetLimit) -> BudgetLimit:
        limits = asdict(self.limit)
        current = asdict(self.used)
        delta = asdict(debit)
        next_values = {}
        for key in limits:
            next_values[key] = current[key] + delta[key]
            if limits[key] and next_values[key] > limits[key]:
                raise BudgetExceeded(key)
        self.used = BudgetLimit(**next_values)
        return self.used

    def remaining(self) -> BudgetLimit:
        return BudgetLimit(**{key: max(0, value - asdict(self.used)[key]) if value else 0 for key, value in asdict(self.limit).items()})
