"""A small demo of the whole system. Run it with: python demo.py"""

import json
import random
import tempfile
from pathlib import Path

from smart_credit.audit_log import AuditLog
from smart_credit.data_export import AccessDenied
from smart_credit.decision import Application, Outcome
from smart_credit.pipeline import LoanReviewSystem
from smart_credit.review_queue import ReviewQueue

DEMO_KEY = b"demo-key-real-systems-read-AUDIT_PSEUDONYM_KEY"

APPLICANTS = [
    ("anna", Application("anna", 34, 4200, 600, 5000, 0), False),
    ("ben", Application("ben", 41, 3000, 1500, 9000, 3), False),
    ("carla", Application("carla", 29, 3500, 1000, 8000, 1), False),
    ("dino", Application("dino", 52, 2500, 1200, 20000, 1), True),
]


def run_demo(print_fn=print):
    """Run the whole flow. Returns a short summary that the tests check."""
    out = print_fn
    with tempfile.TemporaryDirectory() as folder:
        log = AuditLog(Path(folder) / "audit.jsonl", pseudonym_key=DEMO_KEY)
        queue = ReviewQueue(rng=random.Random(42), audit_log=log)
        system = LoanReviewSystem(
            log, tokens={f"token-{name}": name for name, _, _ in APPLICANTS}, queue=queue
        )

        out("1. Scoring four applications")
        for name, application, contested in APPLICANTS:
            decision = system.submit(application, contested=contested)
            note = " (customer contested)" if contested else ""
            out(f"   {name}: {decision.outcome.value}, risk {decision.risk_score}, "
                f"confidence {decision.confidence}{note}")
            for factor in decision.main_factors:
                out(f"      because {factor}")

        out("\n2. Cases waiting for a person")
        for item in system.pending_reviews():
            out(f"   case {item.item_id}: {item.decision.customer_id}, reason {item.reason.value}")

        out("\n3. A person decides two cases and writes down why")
        ben_case = next(i for i in system.pending_reviews() if i.decision.customer_id == "ben")
        carla_case = next(i for i in system.pending_reviews() if i.decision.customer_id == "carla")
        system.resolve_review(ben_case.item_id, "Alice", Outcome.DECLINE, "Debt level confirmed in documents")
        system.resolve_review(carla_case.item_id, "Alice", Outcome.APPROVE, "Payslips show a stable income")
        out(f"   still waiting: {len(system.pending_reviews())}")

        out("\n4. Ben exports all of his own data")
        package = system.export_my_data(token="token-ben", customer_id="ben")
        parsed = json.loads(package)
        out(package)

        out("\n5. Anna tries to export Ben's data")
        refused = False
        try:
            system.export_my_data(token="token-anna", customer_id="ben")
        except AccessDenied as error:
            refused = True
            out(f"   refused: {error}")

        out("\n6. The audit log")
        for entry in log.read_all():
            who = f", reviewer {entry['reviewer']}" if entry["reviewer"] else ""
            out(f"   #{entry['index']} {entry['event_type']} -> {entry['output']}{who}")
        chain_ok = log.verify()
        out(f"   chain intact: {chain_ok}")

        return {
            "entries": len(log.read_all()),
            "chain_ok": chain_ok,
            "refused_export": refused,
            "export_keys": sorted(parsed["data"]),
        }
