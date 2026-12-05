"""Domain-owned ORM and SQL-first ownership manifest for fleet."""

DOMAIN_KEY = "fleet"
ACCOUNTABLE_DOMAIN_OWNER = "Fleet Operations"
MODEL_MODULES = ("app.domains.fleet.models",)
OWNED_TABLES = frozenset({
    "public.vehicles",
    "public.seat_layout_versions",
    "public.vehicle_seats",
    "public.vehicle_compliance_documents",
    "public.trip_operational_exceptions",
})
TABLE_SCOPE = {
    "public.vehicles": "organization",
    "public.seat_layout_versions": "organization",
    "public.vehicle_seats": "organization",
    "public.vehicle_compliance_documents": "organization",
    "public.trip_operational_exceptions": "organization",
}
SQL_FIRST_OBJECTS = {

}
