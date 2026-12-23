# Security Policy

## Supported Versions

QwikEats is under active development. Security fixes are currently evaluated against the latest development branch. No stable production release or formal support window has been announced.

## Reporting a Vulnerability

Please do **not** report exploitable vulnerabilities in public GitHub Issues. Use GitHub's private vulnerability reporting / Security Advisories feature for this repository when enabled. If private reporting is unavailable, contact the repository owner privately through the GitHub profile and request a secure reporting channel. Do not include exploit details in a public discussion.

Please include, where possible: a concise description and potential impact; affected component, version, branch, or commit; reproduction steps or a minimal proof of concept; suggested mitigation; and whether the issue is known to be actively exploited.

## Response

Maintainers will acknowledge reports as reasonably practicable, assess severity and reproducibility, and coordinate a fix and disclosure with the reporter. Response and remediation times are not guaranteed while the project is in its development phase.

## Secrets and Payment Security

- Never commit API keys, access tokens, passwords, database URLs with credentials, Razorpay secrets, webhook secrets, or signing keys.
- Use local environment files and deployment secret stores.
- Do not include real student personal data or payment information in bug reports, test fixtures, screenshots, or logs.
- Report authentication, authorization, payment verification, refund, and order-integrity vulnerabilities privately.
