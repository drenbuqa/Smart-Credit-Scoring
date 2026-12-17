import pytest

from smart_credit.baseline import baseline_score
from smart_credit.decision import Application, Outcome, Source


def make_application(**changes):
    values = dict(
        customer_id="customer-1",
        age=35,
        monthly_income=4000,
        monthly_debt_payments=400,
        loan_amount=5000,
        late_payments_last_year=0,
    )
    values.update(changes)
    return Application(**values)


def test_safe_applicant_is_approved():
    decision = baseline_score(make_application())
    assert decision.outcome == Outcome.APPROVE
    assert decision.risk_score == 0.0
    assert decision.confidence == 1.0
    assert decision.source == Source.BASELINE


def test_risky_applicant_is_declined_with_reasons():
    decision = baseline_score(
        make_application(
            monthly_income=2000,
            monthly_debt_payments=1000,
            loan_amount=20000,
            late_payments_last_year=3,
        )
    )
    assert decision.outcome == Outcome.DECLINE
    assert decision.risk_score == 1.0
    assert len(decision.main_factors) == 3


def test_borderline_applicant_has_lower_confidence():
    decision = baseline_score(
        make_application(
            monthly_debt_payments=1200,
            loan_amount=30000,
            late_payments_last_year=1,
        )
    )
    assert decision.risk_score == 0.6
    assert decision.outcome == Outcome.DECLINE
    assert decision.confidence == 0.6


def test_risk_and_confidence_stay_in_range():
    decision = baseline_score(make_application(late_payments_last_year=10))
    assert 0.0 <= decision.risk_score <= 1.0
    assert 0.5 <= decision.confidence <= 1.0


def test_income_must_be_positive():
    with pytest.raises(ValueError):
        make_application(monthly_income=0)
