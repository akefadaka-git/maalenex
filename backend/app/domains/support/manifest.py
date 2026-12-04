"""Domain-owned ORM and SQL-first ownership manifest for support."""

DOMAIN_KEY = "support"
ACCOUNTABLE_DOMAIN_OWNER = "Passenger Support"
MODEL_MODULES = ("app.domains.support.models",)
OWNED_TABLES = frozenset({
    "public.support_cases",
})
TABLE_SCOPE = {
    "public.support_cases": "booking",
}
SQL_FIRST_OBJECTS = {

}
