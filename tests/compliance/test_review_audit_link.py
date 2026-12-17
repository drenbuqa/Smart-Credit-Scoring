"""Compliance tests for the link between the review queue and the audit log.

Every routed decision and every human review must leave a record
(AI Act Art 12 and 14, GDPR Art 22).
"""

import random

import pytest

from smart_credit.audit_log import AuditLog
from smart_credit.decision import Decision, Outcome, Source
from smart_credit.review_queue import ReviewQueue

KEY = b"test-secret-key"


class NeverSample(random.Random):
    def random(self):
        return 0.99


def make_decision(customer="customer-123", outcome=Outcome.APPROVE, confidence=0.95):
    return Decision(
        customer_id=customer,
        outcome=outcome,
        risk_score=0.2,
        confidence=confidence,
        source=Source.MODEL,
        model_version="2.3.1",
        main_factors=("debt to income ratio",),
    )


@pytest.fixture
def setup(tmp_path):
    log = AuditLog(tmp_path / "audit.jsonl", pseudonym_key=KEY)
    queue = ReviewQueue(rng=NeverSample(), audit_log=log)
    return queue, log, tmp_path


def test_decision_that_stands_is_logged(setup):
    queue, log, _ = setup
    queue.route(make_decision())
    entries = log.read_all()
    assert [e["event_type"] for e in entries] == ["decision"]
    assert entries[0]["output"] == "approve"
    assert entries[0]["model_version"] == "2.3.1"
    assert entries[0]["main_factors"] == ["debt to income ratio"]


def test_queued_decision_is_logged_as_review(setup):
    queue, log, _ = setup
    queue.route(make_decision(confidence=0.5))
    entries = log.read_all()
    assert [e["event_type"] for e in entries] == ["review_queued"]
    assert entries[0]["output"] == "review"


def test_human_review_is_logged_with_reviewer_and_outcome(setup):
    queue, log, _ = setup
    queue.route(make_decision(outcome=Outcome.DECLINE))
    queue.resolve(1, "Alice", Outcome.APPROVE, "Income documents checked")
    last = log.read_all()[-1]
    assert last["event_type"] == "human_review"
    assert last["reviewer"] == "Alice"
    assert last["output"] == "approve"


def test_full_flow_keeps_the_log_chain_intact(setup):
    queue, log, _ = setup
    queue.route(make_decision())
    queue.route(make_decision(outcome=Outcome.DECLINE))
    queue.resolve(1, "Alice", Outcome.DECLINE, "Confirmed by manual check")
    events = [e["event_type"] for e in log.read_all()]
    assert events == ["decision", "review_queued", "human_review"]
    assert log.verify() is True


def test_log_holds_no_raw_customer_id_or_written_reason(setup):
    queue, _, tmp_path = setup
    queue.route(make_decision(outcome=Outcome.DECLINE))
    queue.resolve(1, "Alice", Outcome.APPROVE, "Customer phoned about a salary rise")
    text = (tmp_path / "audit.jsonl").read_text()
    assert "customer-123" not in text
    assert "salary rise" not in text


def test_case_stays_open_if_the_audit_log_fails(setup):
    queue, _, _ = setup
    queue.route(make_decision(outcome=Outcome.DECLINE))

    class BrokenLog:
        def append(self, **kwargs):
            raise OSError("disk full")

    queue._audit_log = BrokenLog()
    with pytest.raises(OSError):
        queue.resolve(1, "Alice", Outcome.APPROVE, "Checked documents")
    assert len(queue.pending()) == 1
    assert queue.get(1).final_outcome is None


def test_refused_resolution_writes_nothing_to_the_log(setup):
    queue, log, _ = setup
    queue.route(make_decision(outcome=Outcome.DECLINE))
    before = len(log.read_all())
    with pytest.raises(ValueError):
        queue.resolve(1, "Alice", Outcome.APPROVE, "   ")
    assert len(log.read_all()) == before


def test_queue_still_works_without_an_audit_log():
    queue = ReviewQueue(rng=NeverSample())
    result = queue.route(make_decision(confidence=0.5))
    assert result.outcome == Outcome.REVIEW
    queue.resolve(1, "Alice", Outcome.APPROVE, "Checked documents")
    assert queue.pending() == []
