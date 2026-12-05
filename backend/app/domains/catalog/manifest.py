"""Domain-owned ORM and SQL-first ownership manifest for catalog."""

DOMAIN_KEY = "catalog"
ACCOUNTABLE_DOMAIN_OWNER = "Catalog and GIS"
MODEL_MODULES = ("app.domains.catalog.models",)
OWNED_TABLES = frozenset({
    "public.locations",
    "public.terminals",
    "public.routes",
    "public.route_stops",
})
TABLE_SCOPE = {
    "public.locations": "shared_catalog",
    "public.terminals": "shared_catalog",
    "public.routes": "shared_catalog",
    "public.route_stops": "shared_catalog",
}
SQL_FIRST_OBJECTS = {

}
