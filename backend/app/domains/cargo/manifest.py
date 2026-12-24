"""Domain-owned ORM and SQL-first ownership manifest for Cargo."""
DOMAIN_KEY = "cargo"
ACCOUNTABLE_DOMAIN_OWNER = "Cargo Operations and Evidence Lifecycle"
MODEL_MODULES = (
    "app.domains.cargo.carrier_operations",
    "app.domains.cargo.dispatch",
    "app.domains.cargo.evidence_lifecycle",
    "app.domains.cargo.models",
)
OWNED_TABLES = frozenset({
    "public.cargo_consignments",
    "public.cargo_dispatches",
    "public.cargo_tracking_events",
    "public.carrier_operational_profiles",
    "public.cargo_delivery_proofs",
    "public.cargo_exception_cases",
    "public.cargo_delivery_evidence",
    "public.cargo_delivery_evidence_holds",
    "public.cargo_delivery_evidence_deletion_requests",
    "public.cargo_delivery_evidence_deletion_intents",
    "public.cargo_delivery_evidence_access_grants",
    "public.cargo_delivery_evidence_retention_policies",
    "public.cargo_delivery_evidence_rights_requests",
    "public.cargo_delivery_evidence_classifications",
    "public.cargo_delivery_evidence_retention_assessments",
    "public.cargo_delivery_evidence_copy_inventory",
    "public.cargo_delivery_evidence_tombstones",
    "public.cargo_delivery_evidence_destruction_certificates",
})
TABLE_SCOPE = {
    "public.cargo_consignments": "organization",
    "public.cargo_dispatches": "carrier_organization",
    "public.cargo_tracking_events": "carrier_organization",
    "public.carrier_operational_profiles": "organization",
    "public.cargo_delivery_proofs": "carrier_organization",
    "public.cargo_exception_cases": "carrier_organization",
    "public.cargo_delivery_evidence": "carrier_organization",
    "public.cargo_delivery_evidence_holds": "carrier_organization",
    "public.cargo_delivery_evidence_deletion_requests": "carrier_organization",
    "public.cargo_delivery_evidence_deletion_intents": "carrier_organization",
    "public.cargo_delivery_evidence_access_grants": "carrier_organization",
    "public.cargo_delivery_evidence_retention_policies": "global_policy",
    "public.cargo_delivery_evidence_rights_requests": "carrier_organization",
    "public.cargo_delivery_evidence_classifications": "carrier_organization",
    "public.cargo_delivery_evidence_retention_assessments": "carrier_organization",
    "public.cargo_delivery_evidence_copy_inventory": "carrier_organization",
    "public.cargo_delivery_evidence_tombstones": "minimized_cross_tenant_tombstone",
    "public.cargo_delivery_evidence_destruction_certificates": "minimized_cross_tenant_certificate",
}
SQL_FIRST_OBJECTS = {}
