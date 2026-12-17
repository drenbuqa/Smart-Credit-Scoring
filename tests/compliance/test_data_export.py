"""Compliance tests for the data export service (GDPR Art 15 and Art 20)."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from smart_credit.audit_log import AuditLog
from smart_credit.data_export import AccessDenied, DataExportService, RateLimited

KEY = b"test-secret-key"
START = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)

PROFILES = {
    "customer-1": {"name": "Anna Example", "monthly_income": 4200},
    "customer-2": {"name": "Ben Other", "monthly_income": 3100},
}
DECISIONS = {
    "customer-1": [{"outcome": "approve", "risk_score": 0.2}],
    "customer-2": [{"outcome": "decline", "risk_score": 0.7}],
}


class Clock:
    def __init__(self):
        self.now = START

    def __call__(self):
        return self.now


@pytest.fixture
def setup(tmp_path):
    log = AuditLog(tmp_path / "audit.jsonl", pseudonym_key=KEY)
    clock = Clock()
    service = DataExportService(
        log,
        tokens={"token-1": "customer-1", "token-2": "customer-2"},
        clock=clock,
    )
    service.register_source("profile", lambda cid: PROFILES[cid])
    service.register_source("decisions", lambda cid: DECISIONS[cid])
    return service, log, clock, tmp_path


def test_owner_gets_all_their_data_as_json(setup):
    service, _, _, _ = setup
    package = json.loads(service.export(token="token-1", subject_id="customer-1"))
    assert package["format_version"] == "1.0"
    assert package["subject_id"] == "customer-1"
    assert package["data"]["profile"] == PROFILES["customer-1"]
    assert package["data"]["decisions"] == DECISIONS["customer-1"]


def test_export_never_contains_another_customers_data(setup):
    service, _, _, _ = setup
    text = service.export(token="token-1", subject_id="customer-1")
    assert "Ben Other" not in text
    assert "customer-2" not in text


def test_unknown_token_is_refused(setup):
    service, _, _, _ = setup
    with pytest.raises(AccessDenied):
        service.export(token="wrong-token", subject_id="customer-1")
    with pytest.raises(AccessDenied):
        service.export(token=None, subject_id="customer-1")


def test_customer_cannot_export_someone_elses_data(setup):
    service, _, _, _ = setup
    with pytest.raises(AccessDenied):
        service.export(token="token-1", subject_id="customer-2")


def test_every_export_is_written_to_the_audit_log(setup):
    service, log, _, _ = setup
    service.export(token="token-1", subject_id="customer-1")
    service.export(token="token-2", subject_id="customer-2")
    events = [e["event_type"] for e in log.read_all()]
    assert events == ["data_export", "data_export"]
    assert log.verify() is True


def test_refused_attempts_are_logged_too(setup):
    service, log, _, _ = setup
    with pytest.raises(AccessDenied):
        service.export(token="token-1", subject_id="customer-2")
    entries = log.read_all()
    assert [e["event_type"] for e in entries] == ["data_export_denied"]
    assert entries[0]["output"] == "denied"


def test_audit_log_holds_no_personal_data_or_token(setup):
    service, log, _, tmp_path = setup
    service.export(token="token-1", subject_id="customer-1")
    text = (tmp_path / "audit.jsonl").read_text()
    assert "Anna Example" not in text
    assert "customer-1" not in text
    assert "token-1" not in text


def test_fourth_export_in_one_hour_is_blocked(setup):
    service, log, _, _ = setup
    for _ in range(3):
        service.export(token="token-1", subject_id="customer-1")
    with pytest.raises(RateLimited):
        service.export(token="token-1", subject_id="customer-1")
    assert log.read_all()[-1]["event_type"] == "data_export_rate_limited"


def test_export_is_allowed_again_after_an_hour(setup):
    service, _, clock, _ = setup
    for _ in range(3):
        service.export(token="token-1", subject_id="customer-1")
    clock.now = START + timedelta(hours=1, minutes=1)
    assert service.export(token="token-1", subject_id="customer-1")


def test_rate_limit_is_per_customer(setup):
    service, _, _, _ = setup
    for _ in range(3):
        service.export(token="token-1", subject_id="customer-1")
    assert service.export(token="token-2", subject_id="customer-2")
