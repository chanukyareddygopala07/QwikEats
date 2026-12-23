<div align="center">
  <img src="assets/qwikeats-logo.webp" alt="QwikEats QE speed monogram" width="220" />

  # QwikEats

  **Your campus. Your canteen. Your quick pickup.**

  A campus-focused, takeaway-only food ordering platform for Sri Venkateswara College of Engineering (SVCE), Tirupati.

  [Features](#features) · [Setup](#setup) · [Architecture](#high-level-architecture) · [Documentation](#documentation) · [Contributing](CONTRIBUTING.md)

  ![Project Status](https://img.shields.io/badge/status-in%20development-orange)
  ![Backend](https://img.shields.io/badge/backend-FastAPI-009688)
  ![Mobile](https://img.shields.io/badge/mobile-Expo%20%7C%20React%20Native-4630EB)
  ![License](https://img.shields.io/badge/license-MIT-blue)
</div>

---

## What is included

QwikEats is being developed as a single-college, single-canteen ordering system. Students place and pay for takeaway orders, canteen staff process them, and authorized administrators manage the canteen.

The repository currently contains the backend and development foundation, shared TypeScript contracts, project documentation, CI configuration, and upstream application code being evaluated and adapted. The complete student, staff, and admin workflows are **not yet production-ready**.

Current foundation includes:
- Python FastAPI backend foundation and health/readiness endpoints.
- Asynchronous SQLAlchemy database infrastructure and Alembic migration setup.
- Shared TypeScript package foundation.
- Environment-variable template (`.env.example`).
- Automated CI and backend tests.
- Architecture, repository audit, API/database, and implementation-roadmap documentation.
- Selected upstream Enatega application code, subject to QwikEats-specific adaptation and original license notices.

## Features

### Product scope
- One college: Sri Venkateswara College of Engineering (SVCE), Tirupati.
- One canteen; takeaway and counter collection only.
- Student, authorized canteen staff, and administrator roles.
- Online Razorpay payments (planned; not yet integrated).
- Order pickup number and order-status updates (planned).

### Planned student experience
- Student sign-in and college access verification.
- Browse categories and available food items.
- View item details and customization options.
- Add items to a cart, review the order, and pay online.
- Track order preparation and pickup status.
- View order history and receive notifications.

### Planned canteen workflow
`NEW → ACCEPTED → PREPARING → READY → COLLECTED`

Exceptional states include rejection, cancellation, and applicable refund states. Staff will be able to manage incoming orders, preparation progress, pickup confirmation, and item availability.

### Planned administration
- Menu, category, price, and availability management.
- Student and staff account administration.
- Role and permission management.
- Order, payment, and refund visibility.
- Sales reporting, canteen settings, and audit history.

> **Development status:** These are intended product capabilities, not a claim that every feature is already implemented.

## Setup

QwikEats is under active development. Start with the backend foundation; mobile and web applications require further integration before they can be run as complete QwikEats clients.

## Prerequisites

For backend development: Git, Python 3.13 (or the version pinned by backend configuration), a virtual environment, and PostgreSQL access when testing database-dependent functionality.

For future mobile development: a Node.js version supported by the selected Expo SDK, the package manager specified by the app lockfile, Android Studio/Android SDK for Android, and macOS/Xcode for local iOS builds. Expo/EAS account and signing credentials may be required.

For future dashboard development: the Node.js version and package manager specified by the dashboard project, plus access to the configured QwikEats API environment.

### Backend setup

1. Clone the repository:
   ```bash
   git clone https://github.com/chanukyareddygopala07/QwikEats.git
   cd QwikEats
   ```
2. Create and activate a Python virtual environment:
   ```bash
   cd backend
   python3 -m venv .venv
   source .venv/bin/activate
   ```
   Windows PowerShell:
   ```powershell
   .venv\\Scripts\\Activate.ps1
   ```
3. Install dependencies using the package manager and command documented in [`backend/README.md`](backend/README.md) and `backend/pyproject.toml`. Do not bypass the repository's dependency configuration.
4. Configure local environment variables using `.env.example` and the backend documentation. Never commit real credentials, tokens, database passwords, or payment secrets.
5. Start the backend using the run command documented in `backend/README.md`.
6. Verify the health endpoints:
   ```bash
   curl -i http://127.0.0.1:8001/health
   curl -i http://127.0.0.1:8001/api/v1/health
   ```
   The readiness endpoint may report that the service is not ready when required database configuration or connectivity is unavailable.

## Technologies (tech stack)

| Layer | Technology | Responsibility / status |
|---|---|---|
| Backend API | Python, FastAPI | Application API foundation |
| Validation | Pydantic v2 | Request/response validation |
| Database | PostgreSQL / Supabase PostgreSQL | Application data store |
| ORM | SQLAlchemy 2.x async | Database access |
| Migrations | Alembic | Versioned schema changes |
| Authentication | Supabase Auth | Planned identity/session provider |
| Payments | Razorpay | Planned checkout, verification, refunds |
| Student mobile | React Native, Expo, TypeScript | Android/iOS client; adaptation pending |
| Canteen staff mobile | React Native, Expo, TypeScript | Staff order workflow; adaptation pending |
| Admin dashboard | Next.js, TypeScript | Web administration; adaptation pending |
| Shared contracts | TypeScript shared package | Shared types and API contracts |
| Notifications | Expo Notifications, APNs, FCM | Planned mobile notifications |
| Realtime | Supabase Realtime | Planned read-only order-status updates |
| Testing | Pytest, HTTPX | Backend test foundation |
| CI | GitHub Actions | Automated repository checks |

The inherited customer app baseline is Expo SDK 53 / React Native 0.79.5; the inherited Store App baseline is Expo SDK 54 / React Native 0.81.5. Validate dependency compatibility before adding shared native dependencies such as Razorpay.

## High Level Architecture

```text
 Student Android / iOS apps       Canteen staff app / Admin web
              \                         /
               \      HTTPS + JSON     /
                v                     v
                   Python FastAPI
          - JWT validation and role checks
          - Menu, cart, server-side pricing
          - Orders and pickup numbers
          - Razorpay verification and refunds
          - Staff/admin operations
          - Notification dispatch
                 |       |       |
                 v       v       v
             PostgreSQL Razorpay Expo Push
             (Supabase)   APIs   (APNs/FCM)
                 |
          Supabase Storage
          Supabase Realtime
          (authorized read-only status updates)
```

FastAPI is intended to own trusted business operations and database writes. Clients must not be trusted to calculate final prices, confirm payments, assign privileged roles, or perform protected order-state transitions. Supabase Auth issues user sessions; the API validates access tokens and enforces application authorization. Supabase Realtime is intended for authorized status observation, not direct client-side mutation of business records.

## Documentation

Project documentation is maintained in [`docs/`](docs/). Important documents include:
- `docs/M0.1_REPOSITORY_AUDIT.md` — inherited repository and upstream-code audit.
- `docs/M0.2_ARCHITECTURE_DECISIONS.md` — selected architecture and reuse decisions.
- `docs/M0.2_COMPONENT_REUSE_MATRIX.md` — component reuse/adaptation decisions.
- `docs/M0.2_API_AND_DATABASE_DESIGN.md` — API and database design.
- `docs/M0.2_IMPLEMENTATION_ROADMAP.md` — milestone plan.
- `docs/M0.3_FOUNDATION_REPORT.md` — backend and repository foundation report.

Check that each document exists on the target branch before relying on its link.

## Disclaimer

QwikEats is an independent student-led software project developed for the SVCE campus use case. It is not an official product of Sri Venkateswara College of Engineering unless the institution separately confirms or authorizes that status.

QwikEats is not affiliated with, endorsed by, or sponsored by Enatega. Certain parts of the repository are derived from or adapted from third-party open-source projects. Their original copyright notices, license files, and attribution requirements must be retained. See [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

Payment processing is intended to be handled by Razorpay. QwikEats does not store raw card credentials or UPI PINs. Payment availability, refunds, and disputes are subject to the provider's terms and the final production implementation.

This project is under development and is provided without a guarantee of production availability, uninterrupted service, or fitness for a particular purpose.

## Contact Us

- GitHub repository: [chanukyareddygopala07/QwikEats](https://github.com/chanukyareddygopala07/QwikEats)
- Bug reports and feature discussions: [GitHub Issues](https://github.com/chanukyareddygopala07/QwikEats/issues).
- Security concerns: follow [`SECURITY.md`](SECURITY.md); do not publish vulnerability details in a public issue.

## Project Setup Guide

The repository is being migrated incrementally from upstream application projects into the QwikEats architecture. Use each project's own README and lockfile as the source of truth for install commands. Do not assume every proposed directory or application is already present.

### Recommended local full-stack order
1. **Backend** — configure the environment, start FastAPI, and verify health/readiness.
2. **Database** — configure development PostgreSQL/Supabase and apply only migrations documented for the current milestone.
3. **Shared package** — build or link shared contracts when required by frontend projects.
4. **Canteen/admin dashboard** — connect the web client to the local API after QwikEats integration is available.
5. **Student app** — connect the mobile client to the same API and test on a simulator/device.
6. **Canteen staff app** — connect the staff client and validate the order lifecycle.
7. **End-to-end validation** — test authentication, order creation, payment verification, staff transitions, pickup, and notifications with test credentials.

Keep API base URLs and service credentials in local environment configuration. Never commit `.env` files containing real secrets.

### Admin Dashboard

The planned admin dashboard is based on the Enatega Single-Vendor Admin project and will be adapted for one SVCE canteen. Expected areas include menu/category management, item availability, orders, payments/refunds, user and staff access, reports, and canteen settings. It is not yet a completed QwikEats application. Locate its current source directory and follow its README/lockfile before installing or starting it. Its API integration must target QwikEats FastAPI, not the original Enatega hosted API.

### Customer Web

A separate customer-facing web ordering client is **not part of the initial release scope**. The initial student ordering experience is planned for Android and iOS. Do not deploy an upstream customer web project as if it were a supported QwikEats product.

### Customer App

The student application is planned to use the Enatega Customer App as a starting point, adapted for QwikEats authentication, menu, cart, Razorpay checkout, order tracking, history, and pickup-only ordering. Its inherited baseline is Expo SDK 53 / React Native 0.79.5. It is not yet a finished QwikEats client. Use its package manifest and lockfile for dependency installation. Do not assume Expo Go will support the final payment integration; the native Razorpay module requires a compatible development/native build workflow.

### Restaurant App

QwikEats has a **canteen staff app**, not a restaurant marketplace app. The Enatega Store App is the starting point for staff order processing. It must be adapted to `NEW → ACCEPTED → PREPARING → READY → COLLECTED`. The inherited baseline is Expo SDK 54 / React Native 0.81.5. Missing QwikEats-specific work includes the complete READY/COLLECTED flow and menu/category/item availability management. Remove irrelevant delivery, rider, wallet, payout, earnings, and bank-management features as part of the planned adaptation.

### Building Development Versions

The following commands describe the intended direction. They become executable only after the corresponding app is configured for QwikEats and native dependencies have been validated.

#### Build for Android
```bash
npx expo run:android
```
For EAS after configuration and credentials are ready:
```bash
eas build --profile development --platform android
```

#### Build for iOS
```bash
npx expo run:ios
```
For EAS after configuration and credentials are ready:
```bash
eas build --profile development --platform ios
```

Razorpay native integration, Expo SDK compatibility, Android Gradle configuration, iOS CocoaPods configuration, and UPI app-return behavior must be validated before these are treated as supported QwikEats build commands.

## License

QwikEats-owned code is intended to be licensed under the MIT License. See [`LICENSE`](LICENSE). Third-party and inherited source code remains subject to its original license and copyright terms; see [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) and retain upstream license files in their respective source directories.
