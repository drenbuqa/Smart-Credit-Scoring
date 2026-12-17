"""Compliance tests for the decision audit log (AI Act Art 12 and 14, GDPR Art 5 and 22)."""

from datetime import datetime, timezone

from smart_credit.audit_log import AuditLog, pseudonymise

KEY = b"test-secret-key"


def make_log(tmp_path):
    return AuditLog(tmp_path / "audit.jsonl", pseudonym_key=KEY)


def add_entry(log, customer="customer-123", output="approve"):
    return log.append(
        subject_id=customer,
        event_type="decision",
        inputs={"income": 4200, "debt": 900},
        output=output,
        confidence=0.91,
        model_version="2.3.1",
        main_factors=["debt to income ratio"],
    )


def test_entries_are_chained_and_verify(tmp_path):
    log = make_log(tmp_path)
    for _ in range(3):
        add_entry(log)
    entries = log.read_all()
    assert entries[0]["prev_hash"] == "0" * 64
    assert entries[1]["prev_hash"] == entries[0]["entry_hash"]
    assert entries[2]["prev_hash"] == entries[1]["entry_hash"]
    assert log.verify() is True


def test_changing_an_entry_is_detected(tmp_path):
    log = make_log(tmp_path)
    for _ in range(3):
        add_entry(log)
    text = log.path.read_text(encoding="utf-8")
    log.path.write_text(text.replace('"output": "approve"', '"output": "decline"', 1), encoding="utf-8")
    assert log.verify() is False


def test_deleting_a_middle_entry_is_detected(tmp_path):
    log = make_log(tmp_path)
    for _ in range(3):
        add_entry(log)
    lines = log.path.read_text(encoding="utf-8").splitlines()
    del lines[1]
    log.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert log.verify() is False


def test_no_raw_personal_data_is_stored(tmp_path):
    log = make_log(tmp_path)
    add_entry(log, customer="customer-123")
    stored = log.path.read_text(encoding="utf-8")
    assert "customer-123" not in stored
    assert "4200" not in stored
    assert pseudonymise("customer-123", KEY) in stored


def test_pseudonym_depends_on_the_secret_key():
    assert pseudonymise("customer-123", b"key-a") == pseudonymise("customer-123", b"key-a")
    assert pseudonymise("customer-123", b"key-a") != pseudonymise("customer-123", b"key-b")


def test_log_is_append_only(tmp_path):
    log = make_log(tmp_path)
    add_entry(log)
    before = log.path.read_bytes()
    add_entry(log, output="decline")
    after = log.path.read_bytes()
    assert after.startswith(before)
    assert len(after) > len(before)


def test_every_entry_has_a_future_retention_date(tmp_path):
    log = make_log(tmp_path)
    entry = log.append(
        subject_id="customer-123",
        event_type="decision",
        inputs={},
        output="approve",
        now=datetime(2026, 12, 17, tzinfo=timezone.utc),
    )
    assert entry["retention_until"] > "2026-12-17"


def test_rewriting_an_entry_and_its_own_hash_still_breaks_the_chain(tmp_path):
    """A forger who fixes the changed entry's own hash is still caught by the next entry."""
    import json

    from smart_credit.audit_log import _entry_hash

    log = make_log(tmp_path)
    for _ in range(3):
        add_entry(log)
    entries = log.read_all()
    forged = {k: v for k, v in entries[1].items() if k != "entry_hash"}
    forged["output"] = "decline"
    entries[1] = {**forged, "entry_hash": _entry_hash(forged)}
    log.path.write_text("".join(json.dumps(e, sort_keys=True) + "\n" for e in entries))
    assert log.verify() is False
