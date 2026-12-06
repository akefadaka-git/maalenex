"""Domain-owned ORM and SQL-first ownership manifest for fares."""

DOMAIN_KEY = "fares"
ACCOUNTABLE_DOMAIN_OWNER = "Finance and Fares"
MODEL_MODULES = ("app.domains.fares.models",)
OWNED_TABLES = frozenset({
    "public.fares",
    "public.fare_versions",
    "public.fare_approvals",
})
TABLE_SCOPE = {
    "public.fares": "organization",
    "public.fare_versions": "organization",
    "public.fare_approvals": "organization",
}
SQL_FIRST_OBJECTS = {

}
