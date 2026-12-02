# MN-020 — Owner A2 Gate Disposition

**Decision date:** 2026-12-02  
**Repository:** `akefadaka-git/maalenex`  
**Decision source:** Explicit affirmative Owner response in the project conversation on 2026-12-02 to the question: “Do you approve A2 closure with Cargo D01–D14 Legal/DPO evidence remaining a mandatory pre-activation gate?”  
**Decision status:** RECORDED — A2 CLOSED WITH EXPLICIT DEFERRED CONDITIONS

## 1. Owner decision

The Owner approves closure of the current MN-series A2 gate on the basis of the consolidated read-only reconciliation recorded in MN-012, MN-014 and MN-016, with the Cargo D01–D14 Legal/DPO evidence remaining open and mandatory before any Cargo retention activation, evidence deletion, purge, or related production operation.

This decision accepts the A2 evidence package and its stated limitations. It does not represent that unresolved Legal/DPO evidence is complete, that the global Alembic graph has been implemented, or that the D3=C registry has been implemented.

## 2. Accepted A2 findings

The Owner disposition accepts the following as A2 outcomes:

1. **Migration-to-model ownership:** the two previously unmapped cases are resolved by exact source mapping. SQL-first MITP, GIS and database-native exceptions remain explicitly inventoried.
2. **Migration DAG:** the enumerated Passenger/MITP/GIS, Platform/Move and Cargo source migration parent relationships and exact candidate Git ancestry comparisons are reconciled. No global integrated Alembic head is asserted; producing and testing the integrated graph is A3 work.
3. **D3=C registry:** the domain-owned manifest / single central registry ownership contract and SQL-first exception policy are accepted as the A2 design. Implementation and import-once / duplicate-table tests remain A3 work.
4. **Cargo replacement architecture:** the separately reconciled replacement retention architecture is accepted as A3 input. Neither PR #50 nor PR #51 is selected unchanged.
5. **Platform scope:** preserve frozen Platform A1 v1.1 as the current baseline. The proposed v1.2 remains unapproved and unfrozen unless separately approved through a versioned decision.

## 3. Mandatory deferred Cargo conditions

Cargo D01–D14 Legal/DPO/Owner evidence remains **OPEN**. This approval does not waive or deem complete any missing item.

Before any retention schedule is activated, or any Cargo evidence is deleted, purged, irreversibly altered, or submitted to an external party, the project must obtain and record the applicable authenticated source records, legal determinations, DPO assessment/decision (including DPIA or threshold determination where applicable), licensing and data-subject rights analysis, residency and international-transfer evidence, processor/subprocessor agreements, approved notices and operational procedures, and explicit Owner acceptance.

Retention and deletion controls must remain inactive-by-default and fail closed until those conditions are satisfied. No statutory retention period is inferred from the engineering documents or this decision.

## 4. Deferred implementation and release gates

This A2 closure does not authorize or perform:

- A3 implementation, branch selection/creation, source-code or migration changes, or feature integration.
- A4 exact-SHA acceptance, independent security review, or production-browser/device verification.
- A5 deployment, production migration, data mutation, retention activation, deletion or purge.
- Merge of PR #61 or any other PR.

A3 requires separate explicit Owner authorization and an approved scope/target. A4 and A5 remain separately gated. Independent review is reserved for immediately before deployment, not A2/A3/A4.

## 5. Evidence basis

- MN-012 final A2 reconciliation refresh, section 12.
- MN-014 Cargo canonical retention architecture and replacement-governance reconciliation.
- MN-016 unified migration/model manifest, static DAG, exact ancestry, D3=C registry contract and SQL-first exception inventory.
- Documentation branch: `docs/mn-008-012-a2-completion`.
- A2 evidence commit immediately preceding this decision record: `48f5153d5189f73dd76ce24c000516bcf502ecb0`.

## 6. Final gate status

| Gate / condition | Disposition |
|---|---|
| Current MN-series A2 | **CLOSED — Owner-approved with explicit deferred conditions** |
| Cargo D01–D14 Legal/DPO/Owner evidence | **OPEN — mandatory before Cargo retention/deletion activation** |
| Integrated global Alembic graph | A3 implementation and verification |
| D3=C registry implementation | A3 implementation and verification |
| A3 implementation | NOT AUTHORIZED by this decision |
| A4 verification / independent review | NOT AUTHORIZED by this decision |
| A5 deployment | NOT AUTHORIZED |

This is the recorded A2 gate disposition. It must not be represented as Cargo legal/privacy approval, integrated migration verification, implementation acceptance, or deployment authorization.
