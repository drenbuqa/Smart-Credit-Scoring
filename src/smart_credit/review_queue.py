"""Human review queue.

Decisions that are uncertain, contested, high stakes or picked as a random
sample are not finished automatically. They wait in this queue until a person
decides and writes down why.

Laws covered: GDPR Art 22 (right to human intervention and to contest) and
AI Act Art 14 (human oversight).
"""

import random
from dataclasses import dataclass, replace
from enum import Enum

from smart_credit.decision import Decision, Outcome

CONFIDENCE_THRESHOLD = 0.70
SAMPLE_RATE = 0.02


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
    ):
        self.confidence_threshold = confidence_threshold
        self.sample_rate = sample_rate
        self._rng = rng or random.Random()
        self._items: list[ReviewItem] = []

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
        if reason is None:
            return decision
        item = ReviewItem(item_id=len(self._items) + 1, decision=decision, reason=reason)
        self._items.append(item)
        return replace(decision, outcome=Outcome.REVIEW)

    def pending(self) -> list[ReviewItem]:
        return [item for item in self._items if item.status == "pending"]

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
        item.status = "resolved"
        item.final_outcome = final_outcome
        item.reviewer = reviewer
        item.written_reason = written_reason
        return item
