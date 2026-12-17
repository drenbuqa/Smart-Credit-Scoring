"""The demo must run from start to finish and end with a valid audit log."""

from smart_credit.demo import run_demo


def test_demo_runs_and_keeps_the_audit_log_intact():
    result = run_demo(print_fn=lambda *_: None)
    assert result["chain_ok"] is True
    assert result["refused_export"] is True
    assert result["export_keys"] == ["applications", "decisions", "human_reviews"]
    assert result["entries"] == 8
