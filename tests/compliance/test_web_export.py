"""Compliance tests for the data export endpoint (GDPR Art 15 and Art 20).

The endpoint is GET /v1/me/export?format=json with a bearer token. It must be
authenticated, rate limited and logged, and it must only return the data of
the token's owner.
"""

import json
import random
import threading
import urllib.error
import urllib.request
from datetime import datetime, timezone
from wsgiref.simple_server import WSGIRequestHandler, make_server
from wsgiref.util import setup_testing_defaults

import pytest

from smart_credit.audit_log import AuditLog
from smart_credit.decision import Application
from smart_credit.pipeline import LoanReviewSystem
from smart_credit.review_queue import ReviewQueue
from smart_credit.web import create_app

KEY = b"test-secret-key"
NOW = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)


class NeverSample(random.Random):
    def random(self):
        return 0.99


@pytest.fixture
def setup(tmp_path):
    log = AuditLog(tmp_path / "audit.jsonl", pseudonym_key=KEY)
    queue = ReviewQueue(rng=NeverSample(), audit_log=log)
    system = LoanReviewSystem(
        log,
        tokens={"token-anna": "anna", "token-ben": "ben"},
        queue=queue,
        clock=lambda: NOW,
    )
    system.submit(Application("anna", 34, 4200, 600, 5000, 0))
    system.submit(Application("ben", 41, 3000, 1500, 9000, 3))
    return create_app(system), log


def call(app, path="/v1/me/export", method="GET", query="format=json", token=None):
    environ = {}
    setup_testing_defaults(environ)
    environ.update({"PATH_INFO": path, "REQUEST_METHOD": method, "QUERY_STRING": query})
    if token:
        environ["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    captured = {}

    def start_response(status, headers):
        captured["status"] = status
        captured["headers"] = dict(headers)

    body = b"".join(app(environ, start_response))
    return captured["status"], captured["headers"], body


def test_valid_token_gets_the_owners_data_as_json(setup):
    app, _ = setup
    status, headers, body = call(app, token="token-ben")
    assert status == "200 OK"
    assert headers["Content-Type"] == "application/json"
    package = json.loads(body)
    assert package["subject_id"] == "ben"
    assert package["data"]["applications"][0]["monthly_income"] == 3000
    assert package["data"]["decisions"][0]["customer_id"] == "ben"


def test_endpoint_never_returns_another_customers_data(setup):
    app, _ = setup
    _, _, body = call(app, token="token-anna")
    text = body.decode()
    assert '"subject_id": "anna"' in text
    assert "ben" not in text
    assert "3000" not in text


def test_missing_token_is_refused(setup):
    app, _ = setup
    status, headers, _ = call(app)
    assert status == "401 Unauthorized"
    assert headers["WWW-Authenticate"] == "Bearer"


def test_wrong_token_is_refused_and_logged_without_the_token(setup, tmp_path):
    app, log = setup
    status, _, _ = call(app, token="guess-123")
    assert status == "401 Unauthorized"
    assert log.read_all()[-1]["event_type"] == "data_export_denied"
    assert "guess-123" not in (tmp_path / "audit.jsonl").read_text()


def test_successful_request_is_written_to_the_audit_log(setup):
    app, log = setup
    before = len(log.read_all())
    call(app, token="token-anna")
    entries = log.read_all()
    assert len(entries) == before + 1
    assert entries[-1]["event_type"] == "data_export"
    assert log.verify() is True


def test_fourth_request_in_one_hour_gets_429(setup):
    app, _ = setup
    for _ in range(3):
        assert call(app, token="token-anna")[0] == "200 OK"
    status, headers, _ = call(app, token="token-anna")
    assert status == "429 Too Many Requests"
    assert "Retry-After" in headers


def test_rate_limit_does_not_block_other_customers(setup):
    app, _ = setup
    for _ in range(4):
        call(app, token="token-anna")
    assert call(app, token="token-ben")[0] == "200 OK"


def test_unsupported_format_is_rejected(setup):
    app, _ = setup
    assert call(app, query="format=xml", token="token-anna")[0] == "400 Bad Request"


def test_only_get_is_allowed(setup):
    app, _ = setup
    status, headers, _ = call(app, method="POST", token="token-anna")
    assert status == "405 Method Not Allowed"
    assert headers["Allow"] == "GET"


def test_unknown_path_is_404(setup):
    app, _ = setup
    assert call(app, path="/v1/admin/export", token="token-anna")[0] == "404 Not Found"


def test_real_http_request_works_end_to_end(setup):
    """Start a real server on a free port and call it like any other client would."""
    app, _ = setup

    class QuietHandler(WSGIRequestHandler):
        def log_message(self, *args):
            pass

    server = make_server("127.0.0.1", 0, app, handler_class=QuietHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/v1/me/export?format=json"
        good = urllib.request.Request(url, headers={"Authorization": "Bearer token-ben"})
        with urllib.request.urlopen(good) as response:
            assert response.status == 200
            assert json.loads(response.read())["subject_id"] == "ben"
        bad = urllib.request.Request(url, headers={"Authorization": "Bearer wrong"})
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(bad)
        assert error.value.code == 401
    finally:
        server.shutdown()
        server.server_close()
