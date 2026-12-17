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
