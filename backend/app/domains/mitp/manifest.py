"""Domain-owned ORM and SQL-first ownership manifest for mitp."""

DOMAIN_KEY = "mitp"
ACCOUNTABLE_DOMAIN_OWNER = "MITP and GIS"
MODEL_MODULES = ()
OWNED_TABLES = frozenset({

})
TABLE_SCOPE = {

}
SQL_FIRST_OBJECTS = {
    "public.tracking_devices": "Legacy MITP source retained for migration, backfill, quarantine and rollback.",
    "public.vehicle_device_assignments": "Legacy MITP source retained for migration, backfill, quarantine and rollback.",
    "public.vehicle_telemetry": "Legacy MITP source retained for migration, backfill, quarantine and rollback.",
}
