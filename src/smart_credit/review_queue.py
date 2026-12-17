"""Human review queue.

Decisions that are uncertain, contested, high stakes or picked as a random
sample are not finished automatically. They wait in this queue until a person
decides and writes down why.

If an audit log is given, every routed decision and every human review is
written to it. A human decision is logged before the case is closed, so a
decision can never be closed without a record.

Laws covered: GDPR Art 22 (right to human intervention and to contest) and
AI Act Art 14 (human oversight), plus AI Act Art 12 (record keeping).
"""

import random
from dataclasses import dataclass, replace
from enum import Enum

from smart_credit.decision import Decision, Outcome

CONFIDENCE_THRESHOLD = 0.70
SAMPLE_RATE = 0.02


def _text(value) -> str:
    """Plain text for enums and other values, so the log holds simple strings."""
    return str(getattr(value, "value", value))


class ReviewReason(str, Enum):
    CONTESTED = "contested"
    LOW_CONFIDENCE = "low_confidence"
    HIGH_STAKES_DECLINE = "high_stakes_decline"
    RANDOM_SAMPLE = "random_sample"


@dataclass
class ReviewItem:
    item_id: int
    decision: Decision
    reason: ReviewReason
    status: str = "pending"
    final_outcome: Outcome | None = None
    reviewer: str | None = None
    written_reason: str | None = None


class ReviewQueue:
    def __init__(
        self,
        confidence_threshold: float = CONFIDENCE_THRESHOLD,
        sample_rate: float = SAMPLE_RATE,
        rng: random.Random | None = None,
        audit_log=None,
    ):
        self.confidence_threshold = confidence_threshold
        self.sample_rate = sample_rate
        self._rng = rng or random.Random()
        self._audit_log = audit_log
        self._items: list[ReviewItem] = []

    def _log(self, decision: Decision, event_type: str, outcome, inputs: dict, reviewer=None):
        """Write one entry to the audit log, if there is one."""
        if self._audit_log is None:
            return
        self._audit_log.append(
            subject_id=decision.customer_id,
            event_type=event_type,
            inputs=inputs,
            output=_text(outcome),
            confidence=decision.confidence,
            model_version=decision.model_version,
            main_factors=list(decision.main_factors),
            reviewer=reviewer,
        )

    def reason_for_review(self, decision: Decision, contested: bool = False) -> ReviewReason | None:
        """Return why a person must look at this decision, or None if it can stand."""
        if contested:
            return ReviewReason.CONTESTED
        if decision.confidence < self.confidence_threshold:
            return ReviewReason.LOW_CONFIDENCE
        if decision.outcome == Outcome.DECLINE:
            return ReviewReason.HIGH_STAKES_DECLINE
        if self._rng.random() < self.sample_rate:
            return ReviewReason.RANDOM_SAMPLE
        return None

    def route(self, decision: Decision, contested: bool = False) -> Decision:
        """Send the decision to the queue if needed, otherwise return it unchanged."""
        reason = self.reason_for_review(decision, contested)
        inputs = {
            "risk_score": decision.risk_score,
            "source": _text(decision.source),
            "contested": contested,
        }
        if reason is None:
            self._log(decision, "decision", decision.outcome, inputs)
            return decision
        item = ReviewItem(item_id=len(self._items) + 1, decision=decision, reason=reason)
        self._items.append(item)
        queued = replace(decision, outcome=Outcome.REVIEW)
        self._log(queued, "review_queued", Outcome.REVIEW, {**inputs, "review_reason": reason.value})
        return queued

    def pending(self) -> list[ReviewItem]:
        return [item for item in self._items if item.status == "pending"]

    def items_for(self, customer_id: str) -> list[ReviewItem]:
        """All review cases, open or closed, that belong to one customer."""
        return [item for item in self._items if item.decision.customer_id == customer_id]

    def get(self, item_id: int) -> ReviewItem:
        for item in self._items:
            if item.item_id == item_id:
                return item
        raise KeyError(f"No review item with id {item_id}")

    def resolve(
        self,
        item_id: int,
        reviewer: str,
        final_outcome: Outcome,
        written_reason: str,
    ) -> ReviewItem:
        """A person decides the case and must write down why."""
        item = self.get(item_id)
        if item.status != "pending":
            raise ValueError("This review item was already resolved")
        if not reviewer.strip():
            raise ValueError("A reviewer name is required")
        if not written_reason.strip():
            raise ValueError("A written reason is required")
        if final_outcome == Outcome.REVIEW:
            raise ValueError("The final outcome must be approve or decline")
        # Log first. If the log fails, the case stays open instead of closing without a record.
        # The written reason is only hashed by the audit log, it is never stored there as text.
        self._log(
            item.decision,
            "human_review",
            final_outcome,
            {
                "item_id": item.item_id,
                "review_reason": item.reason.value,
                "written_reason": written_reason,
            },
            reviewer=reviewer,
        )
        item.status = "resolved"
        item.final_outcome = final_outcome
        item.reviewer = reviewer
        item.written_reason = written_reason
        return item
