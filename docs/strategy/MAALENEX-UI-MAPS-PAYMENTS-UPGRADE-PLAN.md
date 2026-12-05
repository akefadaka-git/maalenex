# MaaleNex UI, Maps and Payments Upgrade Plan

**Status:** Owner-authorized scope; implementation plan  
**Repository:** `akefadaka-git/maalenex`  
**Target workstream:** Passenger experience, with shared platform capabilities  
**Execution policy:** Existing branches only; no merge, production deployment, provider activation, or live payment collection in this increment.

## 1. Objectives

Upgrade MaaleNex into a cohesive, Amharic-first, mobile-ready mobility and logistics platform with a modern visual system, reusable UI primitives, shared navigation/layout patterns, map experiences, and a secure payment architecture.

The implementation must preserve existing passenger search, seat selection, reservation holds, contact verification, reservation recovery, and support workflows. Passenger, MITP, GIS, and Cargo remain bounded domain modules; shared UI must not collapse their backend authorization or data boundaries.

## 2. Delivery sequence

### Phase 0 — Baseline and dependency control
- Reconcile current A2 migration/model and integration evidence before schema-changing work.
- Keep the MN-series evidence PRs and A3 implementation PRs distinct.
- Record exact branch ancestry and exact tested SHA for every change.
- Preserve the synthetic-data-only runtime guard and prohibition on production deployment.

**Exit evidence:** one authoritative migration head, model/migration ownership inventory, integration matrix for Passenger/MITP/GIS/Cargo, known conflicts and explicit deferred conditions.

### Phase 1 — Design system and reusable UI foundation
- Define design tokens for color, typography (including Ethiopic), spacing, radii, elevation, motion, breakpoints, focus, and density.
- Establish reusable primitives: Button, IconButton, TextField, Select, Checkbox, Switch, Badge, Avatar, Card, Table, Pagination, Skeleton, EmptyState, Alert, Toast, Tooltip, Tabs, Breadcrumbs, and LoadingState.
- Establish composition components: AppShell, Header, Sidebar, MobileNavigation, Footer, PageHeader, PageContainer, ContentPanel, Dialog, Modal, Drawer, ConfirmDialog, PreviewPage, and ErrorBoundary.
- Provide keyboard operation, visible focus, semantic landmarks, screen-reader labels, reduced-motion support, and responsive behavior.
- Keep Amharic and English labels in typed locale dictionaries; do not scatter translated strings through component internals.
- Add component-level tests for interaction, accessibility semantics, responsive states, and controlled/uncontrolled behavior.

**Exit evidence:** typed component API, documented usage examples, visual tokens, component tests, and successful frontend typecheck/build.

### Phase 2 — Passenger experience refresh
- Apply the design system to journey discovery, trip cards, seat selection, booking contact, reservation confirmation, account, notifications, and support.
- Introduce consistent page previews and responsive loading/empty/error states.
- Keep reservation references clearly distinct from travel tickets and boarding authorization.
- Preserve server-side validation, idempotency, and session/CSRF behavior.

**Exit evidence:** existing passenger acceptance tests pass; no booking or identity regression; Amharic and English journeys verified.

### Phase 3 — Maps and GIS productization
- Reuse the canonical PostGIS + Martin + MapLibre design; do not introduce a second GIS database or tile stack.
- Provide public map, passenger route/terminal discovery, and role-authorized internal operations map as separate experiences.
- Add reusable map controls, layer toggles, legend, search, feature details, route/stop presentation, loading/error states, and responsive map panels.
- Public maps may expose only approved, published, provenance/licence-eligible geography from sanitized public views.
- Internal vehicle positions remain authenticated, tenant-scoped, permission-gated, time-bounded, and non-cacheable.
- Treat user geolocation as optional, permission-based, and not transmitted unless a separately approved feature requires it.
- Keep unverified route geometry and private operational coordinates out of public maps.

**Exit evidence:** public tile allowlist tests, internal tenant-isolation tests, Maps/MITP integration contract, source/licence review, map UI tests, and browser smoke evidence.

### Phase 4 — Payment architecture (provider-neutral; disabled by default)
- Reconcile the existing double-entry ledger and wallet models before adding payment tables or posting behavior. Do not create a parallel ledger.
- Define a Payment Orchestrator boundary with provider adapters, payment intents, immutable provider event records, verified webhook handling, reconciliation, refunds/reversals, and operational audit events.
- Define a payment state machine with explicit pending, succeeded, failed, expired, cancelled, refunded, and disputed outcomes.
- Enforce server-side amount/currency calculation, ETB minor-unit precision, idempotency, unique provider references, signature verification, replay protection, and transaction/booking ownership checks.
- Never trust browser redirect results as proof of payment. Only verified provider callbacks or server-to-server status confirmation may advance payment state.
- Never store card PAN/CVV, banking passwords, OTPs, or provider secrets in application tables, logs, source control, or browser storage.
- Do not post wallet/ledger entries until payment is verified and applicable accounting policy is approved.
- Build a synthetic provider adapter and contract tests first. Keep live provider adapters and real collection disabled until the Owner selects a provider and its official integration requirements are reviewed.
- Keep ticket issuance and boarding authorization separate from payment success; each needs its own policy and acceptance gates.

**Exit evidence:** payment state-machine tests, idempotency/concurrency tests, webhook signature/replay tests, ledger balancing/reversal tests, reconciliation tests, and an explicit provider/settlement approval record. No live transaction is required for this phase.

### Phase 5 — Platform module integration
- Passenger: journey discovery, booking, wallet/payment status, notifications, support.
- MITP: fleet/device/telemetry operations and tenant-scoped tracking.
- GIS: shared canonical geography, public publication controls, internal operational layers.
- Cargo: consignments, dispatch, carrier operations, delivery evidence and exception resolution.
- Shared UI components may be reused; domain data, permissions, audit, and workflow ownership remain within their modules.
- Define integration contracts and failure behavior before connecting cross-domain actions.

**Exit evidence:** Passenger/MITP/GIS/Cargo integration matrices, contract tests, permission tests, and end-to-end synthetic workflows.

### Phase 6 — A4 verification and deployment readiness
- Run free GitHub Actions only; no paid runners or services.
- Verify every workflow against the exact candidate SHA.
- Run backend tests, Ruff, Alembic single-head and metadata parity checks, PostgreSQL/PostGIS integration tests, frontend unit tests, TypeScript checks, production build, and map/payment contract tests.
- Record failed/skipped tests and artifact links; do not convert missing evidence into a pass.
- Perform independent review as the final predeployment gate if required.
- Deployment, production migrations, provider activation, and live data onboarding remain separate Owner-controlled decisions.

## 3. Target frontend structure

```text
frontend/src/
  app/                 # routing, providers, app bootstrap
  components/
    ui/                # buttons, fields, cards, badges, tables, feedback
    overlays/          # dialog, modal, drawer, confirmation
    navigation/        # header, sidebar, mobile navigation, breadcrumbs
    layout/            # app shell, page container, footer, preview page
    maps/              # map frame, controls, layers, legend, feature panel
  features/
    passenger/         # discovery, booking, reservation, account, support
    mitp/              # fleet, device and tracking operations
    cargo/             # consignment, dispatch and delivery workflows
    payments/          # payment status, methods, history, reconciliation UI
  i18n/                # Amharic and English dictionaries
  styles/              # tokens, themes, typography, global utilities
  test/                # shared test utilities and accessibility helpers
```

This is a target architecture, not a claim that these directories already exist. Components should be extracted incrementally from working pages; avoid a high-risk rewrite.

## 4. Explicit decisions and deferred inputs

- **Payment provider:** not selected. Keep the adapter interface provider-neutral until the Owner selects an eligible provider and its official API/webhook/settlement requirements are reviewed.
- **Production payment activation:** disabled; requires separate authorization, verified provider credentials, callback/TLS configuration, reconciliation operations, and accounting approval.
- **Map source licensing:** source-specific attribution and commercial-use review remains required before public/commercial publication.
- **Cargo evidence retention/deletion:** remains blocked by the separate D01–D14 Legal/DPO/Owner evidence gate; UI work must not activate deletion, purge, or retention jobs.
- **Production data and live operations:** out of scope for these code increments.

## 5. Current baseline observations

- The current GIS integration candidate contains MapLibre public and internal map views, a Martin public-tile configuration, PostGIS-backed public views, and tenant-scoped internal position API controls.
- The current shared application shell provides a header/navigation/footer and language switching, but not the complete reusable component/overlay/sidebar system described above.
- The passenger booking contract explicitly reports payments and travel-ticket issuance as disabled.
- The repository already contains a double-entry ledger foundation and passenger wallet schema on the GIS integration candidate. These must be reconciled with the authoritative Passenger branch before payment implementation.
- Existing Passenger/MITP/GIS/Cargo branches and open PRs are preserved. This plan does not authorize merging them together.

## 6. Acceptance rule

A phase is complete only when the exact candidate SHA, relevant tests, workflow run IDs, and deferred conditions are recorded. A green build alone does not establish payment, GIS, privacy, legal, production, or deployment readiness.
