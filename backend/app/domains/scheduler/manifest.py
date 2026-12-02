"""Domain-owned ORM and SQL-first ownership manifest for scheduler."""

DOMAIN_KEY = "scheduler"
ACCOUNTABLE_DOMAIN_OWNER = "Platform Operations"
MODEL_MODULES = ("app.domains.scheduler.models",)
OWNED_TABLES = frozenset({
    "public.scheduler_leases",
    "public.scheduler_runs",
})
TABLE_SCOPE = {
    "public.scheduler_leases": "system",
    "public.scheduler_runs": "system",
}
SQL_FIRST_OBJECTS = {

}
