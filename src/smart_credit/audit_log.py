"""Decision audit log.

An append-only record of every automated decision. Each entry contains the
hash of the previous entry, so any later change or removal in the middle of
the log can be detected. The customer is stored only as a pseudonym, and the
inputs are stored only as a hash, so no raw personal data sits in the log.

Laws covered: AI Act Art 12 and 14, GDPR Art 5(1)(c) and Art 22, and the
Product Liability Directive (evidence of how a decision was made).
"""

import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

GENESIS_HASH = "0" * 64
KEY_ENV_VAR = "AUDIT_PSEUDONYM_KEY"


def load_key_from_env() -> bytes:
    """Read the secret pseudonym key from the environment, never from code."""
    value = os.environ.get(KEY_ENV_VAR)
    if not value:
        raise RuntimeError(f"Set the {KEY_ENV_VAR} environment variable first.")
    return value.encode("utf-8")


def pseudonymise(subject_id: str, key: bytes) -> str:
    """Turn a customer id into a keyed hash that cannot be reversed without the key."""
    return hmac.new(key, subject_id.encode("utf-8"), hashlib.sha256).hexdigest()


def _canonical(data: dict) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"))


def hash_inputs(inputs: dict) -> str:
    """Hash the model inputs so the decision can be checked later without storing them."""
    return hashlib.sha256(_canonical(inputs).encode("utf-8")).hexdigest()


def _entry_hash(body: dict) -> str:
    return hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest()


class AuditLog:
    def __init__(self, path, pseudonym_key: bytes, retention_days: int = 730):
        self.path = Path(path)
        self._key = pseudonym_key
        self._retention_days = retention_days

    def read_all(self) -> list[dict]:
        if not self.path.exists():
            return []
        with self.path.open(encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def append(
        self,
        *,
        subject_id: str,
        event_type: str,
        inputs: dict,
        output: str,
        confidence: float | None = None,
        model_version: str | None = None,
        main_factors: list[str] | None = None,
        reviewer: str | None = None,
        now: datetime | None = None,
    ) -> dict:
        entries = self.read_all()
        previous_hash = entries[-1]["entry_hash"] if entries else GENESIS_HASH
        now = now or datetime.now(timezone.utc)
        body = {
            "index": len(entries),
            "timestamp": now.isoformat(),
            "subject": pseudonymise(subject_id, self._key),
            "event_type": event_type,
            "inputs_hash": hash_inputs(inputs),
            "output": output,
            "confidence": confidence,
            "model_version": model_version,
            "main_factors": main_factors or [],
            "reviewer": reviewer,
            "retention_until": (now + timedelta(days=self._retention_days)).date().isoformat(),
            "prev_hash": previous_hash,
        }
        entry = {**body, "entry_hash": _entry_hash(body)}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, sort_keys=True) + "\n")
        return entry

    def verify(self) -> bool:
        """Return True only if every entry is intact and correctly chained."""
        previous_hash = GENESIS_HASH
        for position, entry in enumerate(self.read_all()):
            body = {k: v for k, v in entry.items() if k != "entry_hash"}
            if entry.get("index") != position:
                return False
            if entry.get("prev_hash") != previous_hash:
                return False
            if _entry_hash(body) != entry.get("entry_hash"):
                return False
            previous_hash = entry["entry_hash"]
        return True
