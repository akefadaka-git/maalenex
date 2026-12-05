"""Domain-owned ORM and SQL-first ownership manifest for location consent."""
DOMAIN_KEY = "location"
ACCOUNTABLE_DOMAIN_OWNER = "Location Privacy and Consent"
MODEL_MODULES = ("app.domains.location.models",)
OWNED_TABLES = frozenset({
    "public.location_consents",
    "public.location_sessions",
    "public.synthetic_location_samples",
})
TABLE_SCOPE = {
    "public.location_consents": "platform_account_resource",
    "public.location_sessions": "platform_account_resource",
    "public.synthetic_location_samples": "platform_account_resource",
}
SQL_FIRST_OBJECTS = {}
