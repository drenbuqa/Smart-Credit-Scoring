# Smart-Credit-Scoring

A smart loan review system. It scores loan applications, sends uncertain or risky decisions to a person, lets customers export their data, and keeps a tamper evident record of every decision.

## Step 1. Which laws apply

| Law | Applies? | Why |
|---|---|---|
| GDPR | Yes | The system processes personal data of loan applicants, and makes automated decisions about them (Art 22). |
| EU AI Act | Yes | Credit scoring of people is a high risk use (Annex III). We need logging, human oversight and records (Art 12 and 14). Obligations for high risk systems start on 2 December 2027. |
| Product Liability Directive | Yes | It applies from 9 December 2026 and treats software as a product. If a wrong decision harms a customer, the audit log is our evidence of how the decision was made. |
| Cyber Resilience Act | Not directly | It covers products with digital elements placed on the market. This project is a prototype and is not sold as a product. A real vendor selling it to banks would need to follow it. |
| Data Act | Only as a design guide | It is mainly about data from connected products. Our data export follows the same idea of easy access and portability, but GDPR Art 15 and 20 are the main legal basis. |

## Three patterns we built

1. Decision audit log
2. Human review queue
3. Data export API

## Step 5. Law map

Each part of the system, the law and article it supports, and where to find the code and the tests.

| Component | Law and article | Code | Tests |
|---|---|---|---|
| Decision audit log | AI Act Art 12 (record keeping), GDPR Art 5(1)(c) (data minimisation), GDPR Art 22 | `src/smart_credit/audit_log.py` | `tests/compliance/test_audit_log.py` |
| Human review queue | GDPR Art 22 (human intervention, right to contest), AI Act Art 14 (human oversight) | `src/smart_credit/review_queue.py` | `tests/compliance/test_review_queue.py` |
| Review queue linked to audit log | AI Act Art 12 and Art 14, GDPR Art 22 | `src/smart_credit/review_queue.py` | `tests/compliance/test_review_audit_link.py` |
| Data export API | GDPR Art 15 (access) and Art 20 (portability), Data Act Art 4 and 5 as a design guide | `src/smart_credit/data_export.py` | `tests/compliance/test_data_export.py` |
| Decision with main factors | GDPR Art 15(1)(h) (meaningful information about the logic) | `src/smart_credit/decision.py` | `tests/test_baseline.py` |
| Baseline scorecard | GDPR Art 22 (transparent, rule based decision) | `src/smart_credit/baseline.py` | `tests/test_baseline.py` |
| Whole flow wired together (score, review, log, export) | AI Act Art 12 and 14, GDPR Art 15 and 22 | `src/smart_credit/pipeline.py` | `tests/compliance/test_pipeline.py` |
| Compliance check in CI | Supports AI Act Art 17 (quality management and testing) | `.github/workflows/ci.yml` | `tests/compliance/` |

## What the tests prove

- The audit log detects a changed or deleted entry in the middle of the log, and stores no raw personal data.
- The review queue never closes a case without a reviewer and a written reason, and sends low confidence, contested and declined decisions to a person.
- Every human review is recorded in the audit log before the case closes.
- A customer can only export their own data, exports are limited to 3 per hour, and every attempt is logged.

## Known limits

- The audit log detects changes and deletions in the middle of the log. If the last entries are removed from the end of the file, the chain alone does not detect it. A real system would also store the latest hash somewhere separate.
- Access tokens and the review queue are kept in memory, because this is a prototype.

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

The audit log needs a secret key to pseudonymise customer ids. In real use it is read from the environment variable `AUDIT_PSEUDONYM_KEY` and is never stored in the code. The tests use their own test key.

## What each pattern does

1. **Decision audit log.** Records every decision in a chain where each entry contains the hash of the one before. A changed or deleted entry in the middle is detected. Customers are stored as pseudonyms and inputs only as hashes.
2. **Human review queue.** Sends decisions to a person when confidence is low, when the customer contests, when the decision is a decline, or when it is picked in a small random sample of approvals. A person must write a reason, and a case cannot be closed twice. Every outcome is written to the audit log.
3. **Data export API.** Lets a customer download all their data as JSON. Only the owner of the access token can export their data, exports are limited to 3 per hour, and every attempt is logged.

## Step 4. Automated check in CI

The GitHub Actions workflow in `.github/workflows/ci.yml` runs automatically on every push and pull request. It has two jobs. The first runs all tests. The second runs only the compliance tests in `tests/compliance`, so a broken legal rule shows up as its own failed check.

## Demo

Run `python demo.py` to see the whole system work. It scores four applications, sends three of them to a person, lets a person decide two of them with a written reason, exports one customer's own data, refuses an export for another customer's data, and prints the audit log with its chain check. The code is in `src/smart_credit/pipeline.py` and `src/smart_credit/demo.py`.
