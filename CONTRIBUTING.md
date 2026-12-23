# Contributing to QwikEats

Thank you for your interest in contributing. QwikEats is an evolving campus takeaway-ordering project. Contributions should preserve its single-college, single-canteen, pickup-only product scope.

## Before You Start

1. Read the root [README](README.md) and relevant files in `docs/`.
2. Check existing Issues and Pull Requests to avoid duplicate work.
3. For substantial changes, open an Issue first to agree on the approach and acceptance criteria.
4. Do not introduce delivery, rider, multi-restaurant, wallet, payout, or cash-on-delivery functionality into the initial scope without an approved architecture change.

## Development Principles

- Keep business rules in the FastAPI backend, not trusted to clients.
- Validate prices and payment state on the server.
- Enforce authentication and role-based authorization on protected operations.
- Preserve the order lifecycle and pickup-only workflow.
- Never expose secrets or real student/payment data.
- Keep API contracts and shared types consistent.
- Preserve all upstream copyright notices and license files in inherited code.
- Prefer small, reviewable pull requests.

## Branches and Commits

Create a focused branch from the current integration branch. Examples: `feat/student-auth`, `fix/order-state-validation`, `docs/readme-update`, `test/payment-webhook`. Use clear commit messages. Do not commit secrets, local databases, build artifacts, or dependency directories.

## Pull Request Process

A pull request should explain the problem and proposed change; link related Issues or milestone documentation; list important files changed; include UI screenshots where useful and safe; include tests and their results; describe environment-variable or migration changes; identify security, privacy, payment, and compatibility impacts; and confirm that no secrets or personal data are included. Keep PRs limited to one coherent change and address review feedback before merging.

## Testing and Quality

Run the checks documented by the affected component. For backend changes, include relevant automated tests and verify formatting/linting commands from the backend project configuration. For frontend changes, run scripts defined in that app's `package.json`. Do not claim a test passed unless it was actually run. Test database migrations against a disposable development database before merging.

## API, Database, and Payment Changes

- Document API changes and update shared contracts where applicable.
- Make payment and webhook operations idempotent.
- Verify payment signatures server-side.
- Never trust client-provided totals or payment success callbacks as proof of payment.
- Add authorization checks for staff and administrator actions.
- Avoid destructive migrations; explain rollback and data implications.

## License

By submitting a contribution, you agree that your contribution is provided under the MIT License for QwikEats-owned project code, subject to applicable third-party component licenses. Do not submit code or assets you do not have the right to contribute.
