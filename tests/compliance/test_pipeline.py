"""Compliance tests for the whole flow (AI Act Art 12 and 14, GDPR Art 15 and 22).

These tests check that the audit log, the review queue and the data export
work together on real applications, not only on their own.
"""

import json
import random

import pytest

from smart_credit.audit_log import AuditLog
from smart_credit.data_export import AccessDenied
from smart_credit.decision import Application, Outcome
from smart_credit.pipeline import LoanReviewSystem
from smart_credit.review_queue import ReviewQueue

KEY = b"test-secret-key"


class NeverSample(random.Random):
    def random(self):
        return 0.99


SAFE = Application("anna", 34, 4200, 600, 5000, 0)
RISKY = Application("ben", 41, 3000, 1500, 9000, 3)


@pytest.fixture
def setup(tmp_path):
    log = AuditLog(tmp_path / "audit.jsonl", pseudonym_key=KEY)
    queue = ReviewQueue(rng=NeverSample(), audit_log=log)
    system = LoanReviewSystem(log, tokens={"token-anna": "anna", "token-ben": "ben"}, queue=queue)
    return system, log, tmp_path


def test_confident_approval_stands_and_is_logged(setup):
    system, log, _ = setup
    decision = system.submit(SAFE)
    assert decision.outcome == Outcome.APPROVE
    assert [e["event_type"] for e in log.read_all()] == ["decision"]


def test_risky_application_goes_to_a_person_not_straight_to_decline(setup):
    system, log, _ = setup
    decision = system.submit(RISKY)
    assert decision.outcome == Outcome.REVIEW
    assert len(system.pending_reviews()) == 1
    assert [e["event_type"] for e in log.read_all()] == ["review_queued"]


def test_human_decision_needs_a_reason_and_is_logged(setup):
    system, log, _ = setup
    system.submit(RISKY)
    item = system.pending_reviews()[0]
    with pytest.raises(ValueError):
        system.resolve_review(item.item_id, "Alice", Outcome.DECLINE, "")
    system.resolve_review(item.item_id, "Alice", Outcome.DECLINE, "Documents confirm the debt level")
    last = log.read_all()[-1]
    assert last["event_type"] == "human_review"
    assert last["reviewer"] == "Alice"
    assert system.pending_reviews() == []


def test_export_returns_applications_decisions_and_reviews(setup):
    system, _, _ = setup
    system.submit(RISKY)
    item = system.pending_reviews()[0]
    system.resolve_review(item.item_id, "Alice", Outcome.DECLINE, "Documents confirm the debt level")
    package = json.loads(system.export_my_data(token="token-ben", customer_id="ben"))
    assert package["data"]["applications"][0]["monthly_income"] == 3000
    assert package["data"]["decisions"][0]["outcome"] == "review"
    review = package["data"]["human_reviews"][0]
    assert review["reviewer"] == "Alice"
    assert review["written_reason"] == "Documents confirm the debt level"
    assert review["final_outcome"] == "decline"


def test_export_contains_only_the_owners_data(setup):
    system, _, _ = setup
    system.submit(SAFE)
    system.submit(RISKY)
    text = system.export_my_data(token="token-anna", customer_id="anna")
    assert '"ben"' not in text
    assert "3000" not in text


def test_other_customers_token_is_refused_and_logged(setup):
    system, log, _ = setup
    system.submit(RISKY)
    with pytest.raises(AccessDenied):
        system.export_my_data(token="token-anna", customer_id="ben")
    assert log.read_all()[-1]["event_type"] == "data_export_denied"


def test_audit_log_stays_intact_and_holds_no_personal_data(setup):
    system, log, tmp_path = setup
    system.submit(SAFE)
    system.submit(RISKY)
    item = system.pending_reviews()[0]
    system.resolve_review(item.item_id, "Alice", Outcome.DECLINE, "Documents confirm the debt level")
    system.export_my_data(token="token-ben", customer_id="ben")
    assert log.verify() is True
    text = (tmp_path / "audit.jsonl").read_text()
    assert "ben" not in text  # customer ids are pseudonymised
    assert "Documents confirm" not in text
