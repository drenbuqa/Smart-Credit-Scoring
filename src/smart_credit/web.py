"""Web endpoint for the data export (Python standard library only).

    GET /v1/me/export?format=json
    Authorization: Bearer <token>

The customer is identified by the token, so the endpoint can only ever return
the data of the token's owner. Every request is written to the audit log by
the export service.

Responses: 200 data, 400 unsupported format, 401 missing or wrong token,
404 unknown path, 405 wrong method, 429 too many exports.

Laws covered: GDPR Art 15 and 20, and Data Act Art 4 and 5 as a design guide.
"""

import json
import random
import tempfile
from pathlib import Path
from urllib.parse import parse_qs
from wsgiref.simple_server import make_server

from smart_credit.audit_log import AuditLog
from smart_credit.data_export import AccessDenied, RateLimited
from smart_credit.demo import APPLICANTS, DEMO_KEY
from smart_credit.pipeline import LoanReviewSystem
from smart_credit.review_queue import ReviewQueue

EXPORT_PATH = "/v1/me/export"


def _send(start_response, status, body, extra_headers=()):
    data = body.encode("utf-8")
    headers = [("Content-Type", "application/json"), ("Content-Length", str(len(data)))]
    start_response(status, headers + list(extra_headers))
    return [data]


def _error(start_response, status, message, extra_headers=()):
    return _send(start_response, status, json.dumps({"error": message}), extra_headers)


def create_app(system):
    """Return a WSGI application that serves the export endpoint for this system."""

    def app(environ, start_response):
        if environ.get("PATH_INFO", "") != EXPORT_PATH:
            return _error(start_response, "404 Not Found", "Not found")
        if environ.get("REQUEST_METHOD", "GET") != "GET":
            return _error(start_response, "405 Method Not Allowed", "Use GET", [("Allow", "GET")])

        query = parse_qs(environ.get("QUERY_STRING", ""))
        if query.get("format", ["json"])[0] != "json":
            return _error(start_response, "400 Bad Request", "Only format=json is supported")

        header = environ.get("HTTP_AUTHORIZATION", "")
        token = header[len("Bearer "):] if header.startswith("Bearer ") else ""
        try:
            body = system.export_for_token(token)
        except AccessDenied:
            return _error(start_response, "401 Unauthorized", "Invalid or missing access token",
                          [("WWW-Authenticate", "Bearer")])
        except RateLimited:
            return _error(start_response, "429 Too Many Requests", "Too many exports, try again later",
                          [("Retry-After", "3600")])
        return _send(start_response, "200 OK", body)

    return app


def build_demo_system():
    """A small system with the four demo customers, for trying the endpoint by hand."""
    log = AuditLog(Path(tempfile.mkdtemp()) / "audit.jsonl", pseudonym_key=DEMO_KEY)
    queue = ReviewQueue(rng=random.Random(42), audit_log=log)
    system = LoanReviewSystem(
        log, tokens={f"token-{name}": name for name, _, _ in APPLICANTS}, queue=queue
    )
    for _, application, contested in APPLICANTS:
        system.submit(application, contested=contested)
    return system


def main(port=8000):
    system = build_demo_system()
    print(f"Export endpoint running on http://127.0.0.1:{port}{EXPORT_PATH}?format=json")
    print("Try it in a second terminal:")
    print(f'  curl -H "Authorization: Bearer token-ben" "http://127.0.0.1:{port}{EXPORT_PATH}?format=json"')
    print("Valid demo tokens are token-anna, token-ben, token-carla and token-dino. Stop with Ctrl+C.")
    make_server("127.0.0.1", port, create_app(system)).serve_forever()


if __name__ == "__main__":
    main()
