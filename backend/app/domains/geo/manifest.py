"""Domain-owned ORM and SQL-first ownership manifest for geo."""

DOMAIN_KEY = "geo"
ACCOUNTABLE_DOMAIN_OWNER = "GIS"
MODEL_MODULES = ()
OWNED_TABLES = frozenset({

})
TABLE_SCOPE = {

}
SQL_FIRST_OBJECTS = {
    "geo.*": "PostGIS base tables are SQL-first and managed by canonical GIS migrations.",
    "geo_audit.events": "Append-only GIS audit relation is SQL-first.",
    "geo.publication_views": "GIS publication views are SQL-first.",
    "geo.source_evidence": "GIS provenance evidence relation is SQL-first.",
    "geo_public.iroka_evidence": "Sanitized, time-bounded public evidence view for the IROKA adapter is SQL-first.",
    "database.roles": "Database roles are migration-managed SQL objects.",
    "database.grants": "Database grants are migration-managed SQL objects.",
    "database.rls_policies": "Tenant RLS policies are migration-managed SQL objects.",
    "database.extensions": "PostGIS and other approved extensions are migration-managed SQL objects.",
    "database.triggers": "Database triggers are migration-managed SQL objects.",
    "database.sql_views": "Database-native SQL views are migration-managed SQL objects.",
}
