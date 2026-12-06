"""Domain-owned ORM and SQL-first ownership manifest for platform services."""
DOMAIN_KEY = "platform"
ACCOUNTABLE_DOMAIN_OWNER = "Platform Services"
MODEL_MODULES = ("app.domains.platform.models",)
OWNED_TABLES = frozenset({
    "public.platform_services",
    "public.service_areas",
    "public.service_area_availability",
    "public.service_role_assignments",
})
TABLE_SCOPE = {
    "public.platform_services": "platform_service_registry",
    "public.service_areas": "service_area",
    "public.service_area_availability": "service_area",
    "public.service_role_assignments": "organization_service_role",
}
SQL_FIRST_OBJECTS = {}
