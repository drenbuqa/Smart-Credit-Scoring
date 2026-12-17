"""Data export service.

Lets a customer download all the data held about them in one machine readable
JSON file. Only the customer themselves can export their own data, the number
of exports per hour is limited, and every attempt (allowed or refused) is
written to the audit log without storing the personal data itself.

Laws covered: GDPR Art 15 (right of access) and Art 20 (data portability).
"""

import hmac
import json
from dataclasses import asdict, is_dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum

EXPORT_FORMAT_VERSION = "1.0"
MAX_EXPORTS_PER_HOUR = 3


class ExportError(Exception):
    """Base class for refused exports."""


class AccessDenied(ExportError):
    """The caller is not allowed to export this customer's data."""


class RateLimited(ExportError):
    """Too many exports for this customer in the last hour."""


def _to_jsonable(value):
    """Turn dataclasses, enums and lists into plain JSON friendly values."""
    if is_dataclass(value) and not isinstance(value, type):
        return _to_jsonable(asdict(value))
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {str(k): _to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_jsonable(v) for v in value]
    return value


class DataExportService:
    def __init__(self, audit_log, tokens, max_per_hour=MAX_EXPORTS_PER_HOUR, clock=None):
        """tokens maps a secret access token to the customer id that owns it."""
        self._audit_log = audit_log
        self._tokens = dict(tokens)
        self._max_per_hour = max_per_hour
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._sources = {}
        self._history = {}

    def register_source(self, name, fetch):
        """Add a place where customer data lives. fetch(customer_id) returns its data."""
        self._sources[name] = fetch

    def _customer_for_token(self, token):
        found = None
        candidate = (token or "").encode("utf-8")
        for known, customer in self._tokens.items():
            if hmac.compare_digest(known.encode("utf-8"), candidate):
                found = customer
        return found

    def _log(self, subject_id, event_type, output, now, inputs):
        self._audit_log.append(
            subject_id=subject_id,
            event_type=event_type,
            inputs=inputs,
            output=output,
            now=now,
        )

    def export_for_token(self, token):
        """Export the data of whoever owns this token. The web endpoint uses this."""
        customer = self._customer_for_token(token)
        if customer is None:
            self._log("unknown", "data_export_denied", "denied", self._clock(),
                      {"reason": "unknown or missing token"})
            raise AccessDenied("Invalid or missing access token.")
        return self.export(token=token, subject_id=customer)

    def export(self, *, token, subject_id):
        """Return all data about subject_id as a JSON string, or raise ExportError."""
        now = self._clock()

        if self._customer_for_token(token) != subject_id:
            self._log(subject_id, "data_export_denied", "denied", now,
                      {"reason": "unknown token or other customer"})
            raise AccessDenied("You can only export your own data.")

        recent = [t for t in self._history.get(subject_id, []) if now - t < timedelta(hours=1)]
        if len(recent) >= self._max_per_hour:
            self._log(subject_id, "data_export_rate_limited", "rate_limited", now,
                      {"limit_per_hour": self._max_per_hour})
            raise RateLimited("Too many exports. Please try again later.")
        self._history[subject_id] = recent + [now]

        data = {name: _to_jsonable(fetch(subject_id)) for name, fetch in self._sources.items()}
        package = {
            "format_version": EXPORT_FORMAT_VERSION,
            "exported_at": now.isoformat(),
            "subject_id": subject_id,
            "data": data,
        }
        self._log(subject_id, "data_export", "exported", now,
                  {"sources": sorted(data), "format_version": EXPORT_FORMAT_VERSION})
        return json.dumps(package, indent=2, sort_keys=True)
