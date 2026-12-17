# Smart-Credit-Scoring

A smart loan review system. It scores loan applications, sends uncertain or risky decisions to a person, lets customers export their own data, and keeps a tamper evident record of every decision.

This repository is the homework for Unit 10 (AI governance). It builds three compliance patterns as working code, tests that each legal rule holds, and runs the tests automatically on every push.

## Step 1. Which laws apply

| Law | Applies? | Why |
|---|---|---|
| GDPR | Yes | The system processes personal data of loan applicants, and makes automated decisions about them (Art 22). |
| EU AI Act | Yes | Credit scoring of natural persons is a high risk use (Annex III). We need logging, human oversight and records (Art 12 and 14). High risk obligations for Annex III systems start on 2 December 2027. |
| Product Liability Directive | Yes | It applies to products placed on the market after 9 December 2026, and it treats software as a product. If a wrong decision harms a customer, the audit log is our evidence of how the decision was made. |
| Cyber Resilience Act | Not directly | It covers hardware and software that connects to a device or network and is sold as a product. Pure software as a service is mostly out of scope. Our system is a scoring service run by the lender, and it is only a prototype. It would come into scope if we shipped it as installable software to banks. |
| Data Act | Only as a design guide | It is about data from connected products and cloud data services, and we have no connected devices. Our data export follows the same idea of easy access and portability, but GDPR Art 15 and 20 are the main legal basis. |

## Step 2. The three patterns we built

1. **Decision audit log** (`src/smart_credit/audit_log.py`). Records every decision in a chain where each entry contains the hash of the one before, so a changed or deleted entry is detected. Customers are stored only as pseudonyms, inputs only as hashes, and every entry has a retention date. The secret key for the pseudonyms is read from the environment variable `AUDIT_PSEUDONYM_KEY` and is never stored in the code.
2. **Human review queue** (`src/smart_credit/review_queue.py`). Sends a decision to a person when confidence is below 0.70, when the customer contests it, when it is a decline, or when it is picked in a 2% random sample of approvals. A person must write a reason, a case cannot be closed twice, and every outcome is written to the audit log before the case closes. The lesson slide lets confident declines go through automatically. We send every decline to a person on purpose, because a decline has the biggest effect on a customer (GDPR Art 22).
3. **Data export API** (`src/smart_credit/data_export.py` and `src/smart_credit/web.py`). A customer downloads all data held about them as JSON with `GET /v1/me/export?format=json` and a bearer token. Only the owner of the token gets data, exports are limited to 3 per hour, and every attempt is logged without personal data or tokens.

The patterns work together in `src/smart_credit/pipeline.py`, where an application is scored, routed through the review queue, logged, and kept so the export has real data to return. The scorer is a simple points based scorecard in `src/smart_credit/baseline.py`, and every part shares the structures in `src/smart_credit/decision.py`.

## Step 3. Tests

The tests check that each rule holds, and not only that the code runs. For example, a changed audit entry is detected even if the forger repairs its own hash, a low confidence decision lands in the review queue, a case cannot close without a written reason, a customer cannot export someone else's data, and the audit log never holds raw personal data. We also broke each rule on purpose to confirm that a test fails.

The legal rule tests are in `tests/compliance`. They cover the following.

- The audit log detects a changed or deleted entry and stores no raw personal data.
- The review queue never closes a case without a reviewer and a written reason, and sends low confidence, contested and declined decisions to a person.
- Every human review is recorded in the audit log before the case closes.
- A customer can only export their own data, exports are limited to 3 per hour, and every attempt is logged, both in the code and through the real web endpoint.

## Step 4. Automated check in CI

The GitHub Actions workflow in `.github/workflows/ci.yml` runs automatically on every push and pull request. It has two jobs. The first runs all tests. The second runs only the compliance tests in `tests/compliance`, so a broken legal rule shows up as its own failed check.

## Step 5. Law map

Each part of the system, the law and article it supports, and where to find the code and the tests.

| Component | Law and article | Code | Tests |
|---|---|---|---|
| Decision audit log | AI Act Art 12 and 14, GDPR Art 22, Art 5(1)(c) and (e), Product Liability Directive (evidence) | `src/smart_credit/audit_log.py` | `tests/compliance/test_audit_log.py` |
| Human review queue | GDPR Art 22 (human intervention, right to contest), AI Act Art 14 (human oversight) | `src/smart_credit/review_queue.py` | `tests/compliance/test_review_queue.py` |
| Review queue linked to audit log | AI Act Art 12 and 14, GDPR Art 22 | `src/smart_credit/review_queue.py` | `tests/compliance/test_review_audit_link.py` |
| Data export service | GDPR Art 15 (access) and Art 20 (portability), Data Act Art 4 and 5 as a design guide | `src/smart_credit/data_export.py` | `tests/compliance/test_data_export.py` |
| Data export web endpoint | GDPR Art 15 and Art 20, Data Act Art 4 and 5 as a design guide | `src/smart_credit/web.py` | `tests/compliance/test_web_export.py` |
| Whole flow wired together | AI Act Art 12 and 14, GDPR Art 15 and 22 | `src/smart_credit/pipeline.py` | `tests/compliance/test_pipeline.py` |
| Demo of the whole flow | Shows the patterns working together | `src/smart_credit/demo.py` | `tests/test_demo.py` |
| Decision with main factors | GDPR Art 15(1)(h) (meaningful information about the logic) | `src/smart_credit/decision.py` | `tests/test_baseline.py` |
| Baseline scorecard | GDPR Art 22 (transparent, rule based decision) | `src/smart_credit/baseline.py` | `tests/test_baseline.py` |
| Compliance check in CI | Supports AI Act Art 17 (quality management and testing) | `.github/workflows/ci.yml` | `tests/compliance/` |

## How to run

You need Python 3.12.

```bash
git clone https://github.com/drenbuqa/Smart-Credit-Scoring.git
cd Smart-Credit-Scoring
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest
```

All tests should pass. To run only the compliance tests, use `python -m pytest tests/compliance -v`.

To see the whole system work, run `python demo.py`. It scores four applications, sends three of them to a person, lets a person decide two of them with a written reason, exports one customer's own data, refuses an export for another customer's data, and prints the audit log with its chain check.

To try the export endpoint by hand, run `python serve.py`. In a second terminal, run the following.

```bash
curl -H "Authorization: Bearer token-ben" "http://127.0.0.1:8000/v1/me/export?format=json"
```

The demo tokens are `token-anna`, `token-ben`, `token-carla` and `token-dino`. Without a valid token the endpoint answers 401, and after 3 exports in one hour it answers 429.

## Known limits

- The audit log detects changes and deletions in the middle of the log. If the last entries are removed from the end of the file, the chain alone does not detect it. A real system would also store the latest hash somewhere separate.
- Access tokens, customer data and the review queue are kept in memory, because this is a prototype.
- The export endpoint uses Python's built in server for the demo. A real system would run behind HTTPS.
