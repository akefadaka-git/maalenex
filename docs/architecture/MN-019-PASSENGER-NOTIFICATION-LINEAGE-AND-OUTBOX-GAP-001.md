# MN-019 — Passenger Notification Lineage and Transactional Outbox Gap Reconciliation

**Artifact:** MN-019-PASSENGER-NOTIFICATION-LINEAGE-AND-OUTBOX-GAP-001  
**Version:** 1.0.0  
**Assessment date:** 2026-12-02  
**Status:** A2 READ-ONLY RECONCILIATION — IN-APP INBOX PRESENT; TRANSACTIONAL OUTBOX NOT EVIDENCED  
**Repository:** `akefadaka-git/maalenex`  
**PRs:** #38 Passenger Notifications; #43 Passenger backend connectivity  
**Method:** Read-only source/migration ancestry inspection and exact-head CI evidence review.

## 1. Executive result

PR #38's passenger notification implementation is an ancestor of PR #43's current head. Comparing PR #38 head `046da5e6cb435f2c9baeb2228fc9918287bd584e` to PR #43 current head `b4943934e052d09c5d3c9f58926c990f344ebbab` returns 374 commits ahead, 0 behind, with the PR #38 head as merge base. Thus the in-app inbox and notification routes are present in the PR #43 candidate lineage; they are not a disconnected feature branch that needs to be independently stacked.

The inspected implementation provides a persistent passenger-owned in-app inbox, preferences, deduplication and read/unread APIs. It does **not** evidence a separate transactional outbox table, delivery-attempt ledger, worker/dispatcher, lease/retry/dead-letter state machine or provider adapter framework. Email and SMS preferences default disabled and no external channel is activated.

The notification architecture is therefore **partially implemented**. The durable inbox exists; reliable asynchronous multi-channel delivery is still a separate requirement.

## 2. Exact branch and migration lineage

PR #38:
- Head: `046da5e6cb435f2c9baeb2228fc9918287bd584e`.
- Base branch: `feat/passenger-wallet-service`.
- Base SHA: `94d15c8af349bc5b9c3fd9e9eef4a09859e93c45`.
- OPEN / DRAFT / UNMERGED.
- Backend run #247 / ID `44914789288`: PASS, 51 passed / 9 skipped, migration parity and downgrade/re-upgrade.
- Frontend run #190 / ID `44914789340`: PASS, frontend tests/typecheck/build and Android/PWA validation.

PR #43:
- Current head: `b4943934e052d09c5d3c9f58926c990f344ebbab`.
- PR #38 head is an ancestor of this branch.
- Current PR #43 exact-head backend run #889 / ID `46238840520` and Android run #266 / ID `46238840642` both pass, as detailed in MN-018.
- PR #43 is OPEN / DRAFT / UNMERGED.
- Current PR #43 head is 749 commits ahead and 6 behind canonical main `c988b9d2...`; it is therefore divergent/stale relative to main and cannot be treated as an integration candidate without an authorized A3 reconciliation.
- Comparing PR #43 head to the GIS candidate head `3c3eeb7a211e4978f95140e36f7f4da5d9e52c67` returns 202 ahead / 749 behind, merge base `78884c0f2609edbfc94a24e42d84824bff9eed20`. These branches are divergent.

### Passenger migration sequence in PR #43

| Revision | Parent | Blob SHA |
|---|---|---|
| `0008_wallet_double_entry_ledger` | `0007_operator_invites_support` | `c2905288a21ad33ab8636444e094ea32e18fd47b` |
| `0009_passenger_identity` | `0008_wallet_double_entry_ledger` | `69bd0ca2e66019274c16b7e0a1da9e5af45e81fc` |
| `0010_passenger_support_cases` | `0009_passenger_identity` | `296834e5287ff5ef14ce83432277af7f6cf3b182` |
| `0011_passenger_reports` | `0010_passenger_support_cases` | `868e435f82f43dc45ca647a53bc2b4b678d4d130` |
| `0012_passenger_wallet` | `0011_passenger_reports` | `1139f3fc14c0d33482ab3a24f8f983b437cb9340` |
| `0013_passenger_notifications` | `0012_passenger_wallet` | `696c8b211994c21e35004265e59b1eb9de8b1ef7` |
| `0014_verified_booking_ownership` | `0013_passenger_notifications` | `a19ff53c651e1e011ffa8b00d9f69ab807ada3b5` |
| `0015_scheduler_operations_rbac` | `0014_verified_booking_ownership` | `64969cca8b288c4ced62e6e948c2d2293baac85f` |
| `0016_fleet_compliance` | `0015_scheduler_operations_rbac` | `6ede8bbaec61109ac31e524ff36d172cb0ab7317` |
| `0017_passenger_map_geometry` | `0016_fleet_compliance` | `7c73b0944cf4330fc82f99ceda76e849061e0889` |
| `0018_koybe_boarding_point` | `0017_passenger_map_geometry` | `a0f72080b14d83e6ecabe66892cd9e0153e3a7cb` |

The Platform/Move branch also uses numeric prefixes 0008–0015, but its revision identifiers differ (for example, `0013_location_consent` versus `0013_passenger_notifications`). Numeric filename prefixes are not Alembic revision identifiers. Do not treat matching numeric prefixes alone as a duplicate-revision collision. A global uniqueness and parent-graph check is still required.

## 3. Existing inbox behavior — source inspection

The inspected notification model defines:
- `passenger_notifications`: passenger owner, type, title, body, optional resource reference, unique dedupe key, read timestamp and creation timestamp.
- `passenger_notification_preferences`: one passenger preference row with in-app enabled by default and email/SMS disabled by default.

The service's `create_notification()`:
- checks the passenger's in-app preference;
- queries for an existing notification by dedupe key;
- returns the existing row on a duplicate;
- otherwise adds a `PassengerNotification` to the caller's current SQLAlchemy session.

The service does not independently commit or publish an outbox event. That makes it possible for callers to keep notification creation in the same database transaction as a business mutation, but the inspected implementation is still a direct inbox-row write, not a generic durable dispatcher handoff. The unique dedupe constraint is useful but does not itself provide provider-delivery idempotency or retry recovery.

## 4. Required canonical notification architecture

Retain the current inbox as the user-facing notification record. Add a separate transactional outbox architecture only through a later authorized A3 change.

### Required logical records

- **OutboxEvent:** immutable source event ID/type/version, aggregate/tenant/recipient reference, minimal payload, occurred-at, dedupe key and processing state.
- **DeliveryAttempt:** outbox event, channel, provider adapter/version, attempt number, timestamps, provider reference, result/error class and next retry.
- **InboxNotification:** passenger-owned rendered notification, read state and stable source-event reference.
- **ChannelPreference/Consent:** recipient, channel, purpose, source, status, captured/revoked timestamps and evidence reference.

### Required dispatch lifecycle

`pending → leased → delivered | retry_wait | dead_letter | suppressed`

- Business mutation and outbox event commit atomically in one transaction.
- Worker leases are bounded and expire safely after worker failure.
- Event and inbox creation are idempotent.
- External adapter retries use provider idempotency keys where available.
- Transient/permanent errors are classified; retries are bounded with backoff/jitter.
- Dead-letter replay requires authorization and audit.
- Provider acceptance, actual delivery and unknown outcome remain distinct states.
- Provider failure never rolls back an already committed booking or other valid business mutation.
- No external channel is called before the business transaction commits.

### Channel activation boundaries

- In-app inbox: existing candidate implementation, not merged into main.
- Email/SMS: disabled until channel policy, consent/lawful basis, provider selection, secret custody and operational acceptance are approved.
- WhatsApp Business: not selected or activated.
- Telegram: optional user-initiated integration only after separate approval.
- Push: not implemented; requires device-token lifecycle and privacy/security review.

## 5. UI and workflow acceptance

The notification UI must present:
- unread count and accessible inbox;
- clear event type, time, and authorized resource link;
- explicit read/unread state;
- loading, empty, error, retry and offline states;
- user preferences with clear distinction between in-app and external channels;
- no claim of external delivery based solely on inbox creation;
- Amharic/English content and accessible screen-reader labels;
- safe previews that do not expose sensitive booking, identity, location or Cargo data on lock screens.

The UI must use the same canonical API client, design tokens, navigation and permission checks as other passenger workspaces. Hiding a control is not server authorization.

## 6. A2 disposition and next gates

Completed:
- PR #38 notification code is confirmed as an ancestor of PR #43 current head.
- Passenger notification migration parent is verified as `0012_passenger_wallet`.
- Notification migration and model/service blob identities are recorded.
- PR #43 current-head backend/Android exact CI evidence is captured in MN-018.
- The absence of a separate outbox/dispatcher is explicit.

Outstanding:
1. Reconcile PR #43's stale/divergent branch ancestry against current main and GIS candidate before selecting an A3 integration path.
2. Complete full migration graph and D3=C registry proof.
3. Specify outbox event contracts and event-source coverage across all relevant domains before A3.
4. Implement outbox/worker only after separate A3 authorization.
5. Verify atomicity, retries, idempotency, lease recovery, dead-letter, preference/consent, tenant isolation and provider outage behavior on one exact integrated SHA.
6. Keep external channels disabled until separate approval.

## 7. Final disposition

- PR #38 in-app notification inbox: **SOURCE PRESENT IN PR #43 ANCESTRY**.
- PR #38 current branch: **OPEN / DRAFT / UNMERGED**.
- PR #43 current branch: **OPEN / DRAFT / UNMERGED; exact-head CI pass; divergent/stale relative to main**.
- Transactional outbox/dispatcher: **NOT EVIDENCED AS IMPLEMENTED**.
- External notification providers: **DISABLED / NOT AUTHORIZED**.
- A2: **PARTIAL / NOT CLOSED**.
- A3 implementation, merge and A5 deployment: **NOT AUTHORIZED**.
