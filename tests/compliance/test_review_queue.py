"""Compliance tests for the human review queue (GDPR Art 22, AI Act Art 14)."""

import pytest

from smart_credit.decision import Decision, Outcome, Source
from smart_credit.review_queue import ReviewQueue, ReviewReason


class FixedRandom:
    """A fake random generator that always returns the same number."""

    def __init__(self, value):
        self.value = value

    def random(self):
        return self.value


def make_decision(outcome=Outcome.APPROVE, confidence=0.95, customer_id="customer-1"):
    return Decision(
        customer_id=customer_id,
        outcome=outcome,
        risk_score=0.1,
        confidence=confidence,
        source=Source.MODEL,
        model_version="2.3.1",
        main_factors=("debt payments are above 25% of income",),
    )


def make_queue(random_value=0.99):
    return ReviewQueue(rng=FixedRandom(random_value))


def test_low_confidence_goes_to_a_person():
    queue = make_queue()
    result = queue.route(make_decision(confidence=0.60))
    assert result.outcome == Outcome.REVIEW
    assert queue.pending()[0].reason == ReviewReason.LOW_CONFIDENCE


def test_confident_approval_is_not_queued():
    queue = make_queue()
    result = queue.route(make_decision(confidence=0.95))
    assert result.outcome == Outcome.APPROVE
    assert queue.pending() == []


def test_every_decline_needs_a_person_even_when_confident():
    queue = make_queue()
    result = queue.route(make_decision(outcome=Outcome.DECLINE, confidence=1.0))
    assert result.outcome == Outcome.REVIEW
    assert queue.pending()[0].reason == ReviewReason.HIGH_STAKES_DECLINE


def test_contested_decision_always_goes_to_a_person():
    queue = make_queue()
    result = queue.route(make_decision(confidence=0.99), contested=True)
    assert result.outcome == Outcome.REVIEW
    assert queue.pending()[0].reason == ReviewReason.CONTESTED


def test_random_sample_of_confident_approvals_is_checked():
    queue = make_queue(random_value=0.0)
    result = queue.route(make_decision(confidence=0.99))
    assert result.outcome == Outcome.REVIEW
    assert queue.pending()[0].reason == ReviewReason.RANDOM_SAMPLE


def test_queued_item_keeps_the_original_model_suggestion():
    queue = make_queue()
    queue.route(make_decision(outcome=Outcome.DECLINE, confidence=0.9))
    item = queue.pending()[0]
    assert item.decision.outcome == Outcome.DECLINE
    assert item.decision.main_factors == ("debt payments are above 25% of income",)


def test_a_person_must_write_a_reason():
    queue = make_queue()
    queue.route(make_decision(confidence=0.5))
    item_id = queue.pending()[0].item_id
    with pytest.raises(ValueError):
        queue.resolve(item_id, "Dren", Outcome.APPROVE, "   ")
    assert len(queue.pending()) == 1


def test_final_outcome_must_be_a_real_decision():
    queue = make_queue()
    queue.route(make_decision(confidence=0.5))
    item_id = queue.pending()[0].item_id
    with pytest.raises(ValueError):
        queue.resolve(item_id, "Dren", Outcome.REVIEW, "not sure")


def test_resolving_records_who_decided_and_why():
    queue = make_queue()
    queue.route(make_decision(confidence=0.5))
    item_id = queue.pending()[0].item_id
    item = queue.resolve(item_id, "Dren", Outcome.APPROVE, "Stable income and no late payments")
    assert item.status == "resolved"
    assert item.final_outcome == Outcome.APPROVE
    assert item.reviewer == "Dren"
    assert item.written_reason == "Stable income and no late payments"
    assert queue.pending() == []


def test_an_item_cannot_be_resolved_twice():
    queue = make_queue()
    queue.route(make_decision(confidence=0.5))
    item_id = queue.pending()[0].item_id
    queue.resolve(item_id, "Dren", Outcome.APPROVE, "ok")
    with pytest.raises(ValueError):
        queue.resolve(item_id, "Bora", Outcome.DECLINE, "changed my mind")
