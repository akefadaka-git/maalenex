"""Domain-owned ORM and SQL-first ownership manifest for audit."""

DOMAIN_KEY = "audit"
ACCOUNTABLE_DOMAIN_OWNER = "Platform Security and Audit"
MODEL_MODULES = ("app.domains.audit.models",)
OWNED_TABLES = frozenset({
    "public.audit_events",
})
TABLE_SCOPE = {
    "public.audit_events": "cross_tenant_audit",
}
SQL_FIRST_OBJECTS = {

}
