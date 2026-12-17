"""Shared data structures for the credit scoring system.

Every part of the system (baseline scorer, model adapter, review queue,
audit log, export) uses these same structures, so they fit together.
"""

from dataclasses import dataclass
from enum import Enum


class Outcome(str, Enum):
    APPROVE = "approve"
    DECLINE = "decline"
    REVIEW = "review"


class Source(str, Enum):
    MODEL = "model"
    BASELINE = "baseline"


@dataclass(frozen=True)
class Application:
    """One loan application, with the fields taken from the application form."""

    customer_id: str
    age: int
    monthly_income: float
    monthly_debt_payments: float
    loan_amount: float
    late_payments_last_year: int

    def __post_init__(self):
        if self.monthly_income <= 0:
            raise ValueError("monthly_income must be greater than zero")
        if self.monthly_debt_payments < 0 or self.loan_amount < 0:
            raise ValueError("debt payments and loan amount cannot be negative")
        if self.late_payments_last_year < 0:
            raise ValueError("late payments cannot be negative")


@dataclass(frozen=True)
class Decision:
    """The result for one application. Confidence is between 0 and 1."""

    customer_id: str
    outcome: Outcome
    risk_score: float
    confidence: float
    source: Source
    model_version: str
    main_factors: tuple[str, ...] = ()
