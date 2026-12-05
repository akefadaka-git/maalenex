# MN-015 — Unified MaaleNex Product Experience and Capability Acceptance Specification

**Artifact:** MN-015-UNIFIED-PRODUCT-EXPERIENCE-AND-CAPABILITY-SPEC-001  
**Version:** 1.0.0  
**Assessment date:** 2026-12-02  
**Status:** A2 PRODUCT-INTEGRATION SPECIFICATION — A1 CHANGE CONTROL AND A3 IMPLEMENTATION GATES PRESERVED  
**Repository:** `akefadaka-git/maalenex`  
**Baseline:** `main` at `c988b9d2a3b09c831daa4f1d17fa3b75f69e7e78`  
**Architecture inputs:** Frozen Platform A1 v1.1; unapproved A1 v1.2 proposal; MN-005, MN-007–MN-014  
**Method:** Unified product and experience requirements. No UI source, design token, route, API, workflow or production service was modified.

## 1. Product objective

MaaleNex is to be engineered as one coherent, extensible mobility, marketplace and logistics platform rather than a collection of independently designed modules. “World’s first” or “most powerful” is not a verifiable engineering claim. This specification converts the ambition into measurable product qualities: task completion, safety, accessibility, performance, reliability, integration consistency, operational transparency and extensibility.

This document is an integration specification, not a new competing UI architecture. The existing frozen A1 v1.1 remains authoritative until the Owner explicitly approves a versioned amendment. The A1 v1.2 proposal remains unapproved and unfrozen.

## 2. Unified product experience principles

1. One design system and navigation grammar across the web applications and Android surfaces.
2. One canonical API contract per domain; clients do not independently invent business rules.
3. Role- and permission-aware navigation, actions, data visibility and approval queues.
4. Domain modules remain bounded and independently testable while sharing identity, tenancy, audit, notifications, maps, files and design primitives.
5. Every consequential action exposes its status, authority, history and next permitted action.
6. Progressive disclosure: simple workflows remain simple; advanced controls are available to authorized operators.
7. Responsive, low-bandwidth and resilient operation for real-world mobile network conditions.
8. Amharic-first and English support where specified by the frozen product baseline; translations are versioned and complete.
9. Accessible interaction, keyboard navigation, readable contrast, scalable text and screen-reader semantics.
10. Privacy and security are visible in the experience: purpose, consent, permission, location status and data access are explicit.
11. Synthetic/demo environments are visibly distinguished from live operational environments.
12. No hidden payment, commercial, tracking or notification activation.

## 3. Unified information architecture

The final route inventory must be derived from the registered application routes and approved role matrix. The following are required product areas, not permission to invent or expose routes before reconciliation:

- **Public and discovery:** landing, service/market discovery, route and service information, public help, policy/notice pages.
- **Passenger:** search, trip/booking lifecycle, ticket/booking status where approved, saved journeys, support, notification preferences and account/security.
- **Operator and fleet:** service/route/fleet operations, schedules, capacity, dispatch coordination, service disruptions and operational dashboards.
- **Move:** ride request, matching/assignment, trip status, service areas, safety and support.
- **Cargo:** consignment, dispatch, carrier operations, delivery proof, evidence review, disputes, holds, rights requests and controlled deletion cases.
- **Marketplace and market operations:** discovery, seller/buyer or other approved participant journeys, market/service availability and order lifecycle only where present in the frozen scope.
- **Platform administration:** organizations/tenants, identity, roles/permissions, location consent, service registry, configuration, audit, support and system health.
- **Governance and reporting:** approvals, exception queues, audit evidence, compliance status and role-scoped reports.

A route-by-route inventory must identify application, route, layout shell, role/permission, data contract, loading/error/empty states, localization and test evidence. No route is accepted solely because it renders.

## 4. Shared shell and design-system contract

The shared UI foundation must provide:
- canonical design tokens for color, typography, spacing, density, elevation, borders, radii, motion and responsive breakpoints;
- reusable application shell, header, navigation, breadcrumbs, page title/actions, footer and notification/identity affordances;
- consistent buttons, links, inputs, selectors, date/time controls, tables, cards, dialogs, drawers, tabs, badges, alerts, tooltips and pagination;
- consistent form validation, inline help, destructive-action confirmation and unsaved-change handling;
- standardized loading skeletons, empty states, permission-denied states, stale-data indicators, offline states, retry affordances and recoverable error boundaries;
- consistent data tables with filtering, sorting, pagination, export permissions and column responsiveness;
- consistent charts/maps with legends, source attribution, data freshness and accessible alternatives;
- versioned Amharic/English copy and typography support, including long text and mixed-script layout;
- dark/light themes only if supported by the frozen baseline and tested for contrast;
- no per-page ad hoc colors, spacing, typography, headers, footers or navigation.

Every application must consume the same versioned primitives. Domain-specific components may extend but must not fork global tokens or shell behavior.

## 5. Cross-platform interaction requirements

### Web
- responsive layouts for desktop, tablet and mobile;
- keyboard-first navigation and visible focus;
- deep links to authorized records with safe re-authentication;
- optimistic UI only where rollback and conflict handling are deterministic;
- server-side authorization remains authoritative.

### Android
- native-feeling navigation and lifecycle behavior;
- safe handling of permission prompts, denial, revocation and returning from system settings;
- location access only for a disclosed feature and only while the approved state permits it;
- offline/poor-network feedback and resumable non-sensitive workflows;
- secure token/session storage and explicit logout/revocation;
- screen-reader, dynamic text and touch-target acceptance;
- physical-device acceptance remains distinct from emulator/unit tests.

### Shared behavior
- same business-state vocabulary, permissions, validation rules and error codes;
- same audit/correlation identifiers across client/API events;
- no client-side trust for role, price, fare, ownership, consent or retention decisions;
- concurrency conflicts are presented with a safe refresh/reconcile path.

## 6. Unified workflow and capability requirements

| Capability | Unified product requirement | Required acceptance evidence |
|---|---|---|
| Identity and tenancy | Consistent sign-in/session lifecycle, tenant context, role and permission visibility | Auth/session tests, cross-tenant denial, session expiry/revocation |
| Passenger journeys | Search-to-booking state consistency across web/Android and API | Synthetic end-to-end journey, idempotency, concurrency and error recovery |
| Maps and location | Shared map contract, source/licence provenance, permission lifecycle and safe fallbacks | GIS/API/UI parity, location denial/revocation, attribution and freshness tests |
| Platform/Move | Service registry, location consent, ride lifecycle and service-area rules | Integrated migration/API/UI tests and role-scoped workflow |
| Cargo | Consignment, dispatch, evidence, delivery proof, exception and controlled retention lifecycle | MN-014 state-machine, authorization and audit acceptance |
| Notifications | Transactional outbox, preference/consent, delivery status, retries and channel isolation | Outbox atomicity, idempotency, retry/dead-letter tests; providers remain disabled until approved |
| Files and media | Private upload/download, type/size validation, checksum, scanning status and access expiry | Unauthorized-access denial, malware/type validation and storage-boundary tests |
| Administration | Tenant-scoped registry, role management, approvals, safe configuration and audit | Permission matrix, dual-control and immutable audit tests |
| Reporting | Role-scoped operational and governance views with freshness/source metadata | Metric definitions, query authorization and reconciliation tests |
| Support and incidents | Case linkage, severity, ownership, evidence and user-visible status | Escalation, audit and privacy-boundary tests |
| Localization | Complete Amharic/English user journeys and content parity | Translation completeness, layout overflow and language-switch tests |
| Observability | Correlation IDs, health, traces, metrics and actionable error states | Synthetic monitoring, redaction and incident runbook tests |

Only capabilities already in the frozen scope or approved amendments may be implemented. The table is a cross-domain acceptance contract, not an instruction to expand commercial scope.

## 7. Navigation, roles and authorization

Navigation is derived from server-authoritative permissions. Hiding a menu item is not authorization. Every route, API, object and action must independently enforce permission and tenant scope.

The role matrix must define:
- persona and organization/tenant context;
- view/create/update/approve/export/delete permissions per resource;
- delegated authority and approval limits;
- sensitive-data visibility and masking;
- step-up authentication requirements;
- audit obligations;
- emergency access, expiry and review.

No default broad administrator role, implicit user grant or client-side privilege is permitted. High-impact actions use separation of duties and explicit confirmation with scope and consequence.

## 8. Data presentation and operational intelligence

Dashboards must be decision-oriented, not decorative:
- state metric definition, unit, owner, refresh time and source;
- distinguish live, delayed, stale, estimated and synthetic data;
- expose drill-down only where the viewer has permission;
- provide table/list alternatives to charts and maps;
- show data-quality and missingness warnings;
- avoid comparing unlike populations or time windows;
- export only under explicit permission and audit.

Operational queues must prioritize actionable exceptions: failed payments only if payment is in approved scope, booking/dispatch conflicts, delayed journeys, evidence review, unresolved holds, rights requests, notification failures and system health. Each queue item must show owner, age, severity, blocker and next permitted action.

## 9. Security, privacy and trust UX

- Clear consent and purpose statements at collection time.
- Location indicators and revocation path; no silent background tracking.
- Sensitive fields masked by default and revealed only with authorization.
- Re-authentication/step-up for high-risk actions.
- No secret, access token, private object URL or unnecessary personal data in logs, analytics or error messages.
- Explicit synthetic/demo labels and environment banners.
- User-visible session/device management and revocation.
- Accessible security notices and recovery flows.
- Cargo legal hold, rights review and deletion states shown accurately; no UI action bypasses MN-014 gates.

## 10. Performance, resilience and quality targets

Targets must be baselined on representative devices, data volumes and network profiles before release. The following are proposed acceptance objectives, not claimed measurements:

- Core navigation and cached shell usable on constrained mobile networks.
- Core user interaction feedback within 100 ms for local actions; server-backed actions show immediate pending state and measured completion latency.
- Establish and publish p50/p95 API and UI latency by critical journey; release thresholds are set from baseline and service-level objectives, not guessed.
- No unbounded lists; pagination/virtualization for large datasets.
- Resumable uploads and explicit retry semantics for evidence/media.
- Graceful degradation when maps, notifications or optional providers are unavailable.
- No data loss on transient disconnect for workflows explicitly designed for offline/resume.
- Zero known critical/high security defects at release; documented risk acceptance for any exception.
- Automated accessibility checks plus manual keyboard and screen-reader review.
- Supported-browser and Android-version matrix published and tested.

## 11. Unified route/component/API traceability

The implementation inventory must contain one row per route and one row per shared component with:
- stable identifier;
- owning domain and application;
- user persona and required permissions;
- layout shell and design-system version;
- API endpoint/schema and error contract;
- loading, empty, error, offline and unauthorized states;
- localization keys;
- accessibility requirements;
- analytics/telemetry event with privacy classification;
- unit, integration, end-to-end and physical-device evidence;
- exact commit SHA and workflow run.

A component is not “complete” because it exists; it must be consumed consistently by all applicable pages and pass its acceptance matrix. Duplicate global shells and duplicated business rules are defects.

## 12. Release gates and non-functional acceptance

Before integrated A4:
- canonical route inventory reconciled against every registered application;
- shared shell/tokens/components adopted with no unexplained forks;
- all critical user journeys pass web and Android acceptance where applicable;
- API contracts and migrations are verified on one exact integrated SHA;
- role/tenant authorization tests pass, including negative cases;
- localization and accessibility acceptance passes;
- performance baseline and regression evidence published;
- security/privacy threat model and remediation evidence complete;
- observability, support and rollback/runbook evidence complete;
- no production provider, commercial workflow or real-data activation without its separate approval.

Independent review occurs only immediately before deployment, not during routine A2/A3/A4 work. A5 remains a separate Owner authorization.

## 13. Prioritized implementation sequence after A2/A3 authorization

P0 — integration integrity:
1. Freeze exact branch tips and one unified migration graph.
2. Implement domain-owned model manifests and deterministic central registry.
3. Integrate identity/tenant/permission and shared API contracts.
4. Implement MN-014 Cargo contract only after legal/policy dependencies are resolved for the intended environment.

P1 — coherent product foundation:
5. Reconcile route inventory and remove duplicated shells/tokens.
6. Implement shared responsive web/Android primitives and accessibility/localization.
7. Integrate passenger, platform/Move, maps, Cargo and notification workflows against canonical APIs.
8. Add consistent exception queues, audit and observability.

P2 — operational excellence:
9. Performance and low-bandwidth optimization.
10. Advanced reporting, configurable workflows and safe automation.
11. Disaster recovery, backup/restore, incident and operational readiness exercises.
12. Integrated exact-SHA A4 verification and evidence publication.

No new independent implementation branch is created by this specification. Candidate A3 branch selection remains governed by MN-005 D5=A and requires A2 closure plus separate A3 authorization.

## 14. Final disposition

- MN-015: unified product experience and capability specification delivered when committed; it does not amend or replace frozen A1 v1.1.
- A1 v1.2: remains DRAFT / NOT APPROVED / NOT FROZEN.
- UI implementation: NOT VERIFIED / NOT AUTHORIZED by this A2 document.
- Product capability implementation: NOT VERIFIED / NOT AUTHORIZED by this A2 document.
- A2: remains PARTIAL / NOT CLOSED until all MN-012 exit criteria and explicit Owner closure are evidenced.
- A3, A4 closure, merge, production activation and A5: not authorized by this specification.
