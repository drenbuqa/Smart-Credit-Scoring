"""Simple points based scorecard without any AI.

This is the fallback baseline. It is easy to explain, always available, and
used when the smart component is down, too slow or not sure enough.
"""

from smart_credit.decision import Application, Decision, Outcome, Source

BASELINE_VERSION = "scorecard-1.0"
DECLINE_THRESHOLD = 0.5


def baseline_score(application: Application) -> Decision:
    risk = 0.0
    factors = []

    debt_ratio = application.monthly_debt_payments / application.monthly_income
    if debt_ratio > 0.4:
        risk += 0.4
        factors.append("debt payments are above 40% of income")
    elif debt_ratio > 0.25:
        risk += 0.2
        factors.append("debt payments are above 25% of income")

    if application.late_payments_last_year >= 3:
        risk += 0.4
        factors.append("3 or more late payments in the last year")
    elif application.late_payments_last_year >= 1:
        risk += 0.2
        factors.append("late payments in the last year")

    loan_to_yearly_income = application.loan_amount / (application.monthly_income * 12)
    if loan_to_yearly_income > 0.5:
        risk += 0.2
        factors.append("loan is more than half of yearly income")

    risk = round(min(risk, 1.0), 2)
    outcome = Outcome.DECLINE if risk >= DECLINE_THRESHOLD else Outcome.APPROVE
    # The further the score is from the cut off, the more sure the scorecard is.
    confidence = round(0.5 + abs(risk - DECLINE_THRESHOLD), 2)

    return Decision(
        customer_id=application.customer_id,
        outcome=outcome,
        risk_score=risk,
        confidence=confidence,
        source=Source.BASELINE,
        model_version=BASELINE_VERSION,
        main_factors=tuple(factors),
    )
