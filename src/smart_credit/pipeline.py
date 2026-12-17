"""The whole loan review flow in one place.

An application is scored, routed through the human review queue, and written
to the audit log. The system keeps each customer's applications, decisions and
review cases, so the data export returns real data. This is where the three
patterns (audit log, review queue, data export) work together.

Laws covered: AI Act Art 12 and 14, GDPR Art 15 and Art 22.
"""

from smart_credit.baseline import baseline_score
from smart_credit.data_export import DataExportService
from smart_credit.decision import Application, Decision, Outcome
from smart_credit.review_queue import ReviewItem, ReviewQueue


class LoanReviewSystem:
    def __init__(self, audit_log, tokens, queue: ReviewQueue | None = None, scorer=baseline_score, clock=None):
        """tokens maps a secret access token to the customer id that owns it."""
        self.audit_log = audit_log
        self.queue = queue or ReviewQueue(audit_log=audit_log)
        self._scorer = scorer
        self._applications: dict[str, list[Application]] = {}
        self._decisions: dict[str, list[Decision]] = {}
        self._exports = DataExportService(audit_log, tokens, clock=clock)
        self._exports.register_source("applications", lambda cid: self._applications.get(cid, []))
        self._exports.register_source("decisions", lambda cid: self._decisions.get(cid, []))
        self._exports.register_source("human_reviews", lambda cid: self.queue.items_for(cid))

    def submit(self, application: Application, contested: bool = False) -> Decision:
        """Score an application. Uncertain, contested or declined cases wait for a person."""
        decision = self._scorer(application)
        final = self.queue.route(decision, contested=contested)
        self._applications.setdefault(application.customer_id, []).append(application)
        self._decisions.setdefault(application.customer_id, []).append(final)
        return final

    def pending_reviews(self) -> list[ReviewItem]:
        return self.queue.pending()

    def resolve_review(self, item_id: int, reviewer: str, final_outcome: Outcome, written_reason: str) -> ReviewItem:
        """A person closes a case. The outcome is written to the audit log."""
        return self.queue.resolve(item_id, reviewer, final_outcome, written_reason)

    def export_my_data(self, *, token: str, customer_id: str) -> str:
        """All data held about a customer, as JSON. Only the customer themselves may ask."""
        return self._exports.export(token=token, subject_id=customer_id)

    def export_for_token(self, token: str) -> str:
        """All data held about whoever owns this token, as JSON. Used by the web endpoint."""
        return self._exports.export_for_token(token)
