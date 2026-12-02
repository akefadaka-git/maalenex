"""Deterministic, fail-closed domain model registry for Alembic metadata."""
from importlib import import_module
from types import MappingProxyType

from app.db.base import Base

MANIFEST_MODULES = (
    "app.domains.audit.manifest",
    "app.domains.bookings.manifest",
    "app.domains.cargo.manifest",
    "app.domains.catalog.manifest",
    "app.domains.fares.manifest",
    "app.domains.fleet.manifest",
    "app.domains.geo.manifest",
    "app.domains.identity.manifest",
    "app.domains.ledger.manifest",
    "app.domains.location.manifest",
    "app.domains.mitp.manifest",
    "app.domains.move.manifest",
    "app.domains.notifications.manifest",
    "app.domains.organizations.manifest",
    "app.domains.passengers.manifest",
    "app.domains.platform.manifest",
    "app.domains.reservations.manifest",
    "app.domains.scheduler.manifest",
    "app.domains.support.manifest",
    "app.domains.trips.manifest",
)


def _qualified_table(table) -> str:
    return f"{table.schema or 'public'}.{table.name}"


def _load_registry():
    manifests = [import_module(name) for name in MANIFEST_MODULES]
    manifests.sort(key=lambda item: item.DOMAIN_KEY)

    domain_keys = [item.DOMAIN_KEY for item in manifests]
    if len(domain_keys) != len(set(domain_keys)):
        raise RuntimeError("Duplicate domain_key in model manifests")

    imported_modules: set[str] = set()
    table_owners: dict[str, str] = {}
    table_scopes: dict[str, str] = {}
    sql_first_objects: dict[str, str] = {}
    domain_owners: dict[str, str] = {}

    for manifest in manifests:
        domain_key = manifest.DOMAIN_KEY
        accountable_owner = manifest.ACCOUNTABLE_DOMAIN_OWNER
        if not domain_key or not accountable_owner:
            raise RuntimeError("Every model manifest requires domain_key and accountable owner")
        domain_owners[domain_key] = accountable_owner

        model_modules = tuple(manifest.MODEL_MODULES)
        if len(model_modules) != len(set(model_modules)):
            raise RuntimeError(f"Duplicate model module declared by domain {domain_key}")
        for module_name in model_modules:
            if module_name in imported_modules:
                raise RuntimeError(f"Model module {module_name} is owned/imported more than once")
            imported_modules.add(module_name)
            import_module(module_name)

        owned_tables = set(manifest.OWNED_TABLES)
        scopes = dict(manifest.TABLE_SCOPE)
        if set(scopes) != owned_tables:
            raise RuntimeError(
                f"Domain {domain_key} must classify every owned table exactly once"
            )
        for table_name in sorted(owned_tables):
            if table_name in table_owners:
                raise RuntimeError(
                    f"Table {table_name} has conflicting owners: "
                    f"{table_owners[table_name]} and {domain_key}"
                )
            if not scopes[table_name]:
                raise RuntimeError(f"Table {table_name} has an empty scope classification")
            table_owners[table_name] = domain_key
            table_scopes[table_name] = scopes[table_name]

        for object_name, reason in dict(manifest.SQL_FIRST_OBJECTS).items():
            if object_name in sql_first_objects:
                raise RuntimeError(f"SQL-first object {object_name} has multiple owners")
            if object_name in table_owners:
                raise RuntimeError(f"SQL-first object {object_name} is also ORM-owned")
            if not reason:
                raise RuntimeError(f"SQL-first object {object_name} requires an exclusion reason")
            sql_first_objects[object_name] = f"{domain_key}: {reason}"

    actual_tables = {_qualified_table(table) for table in Base.metadata.tables.values()}
    declared_tables = set(table_owners)
    missing_declarations = actual_tables - declared_tables
    stale_declarations = declared_tables - actual_tables
    if missing_declarations or stale_declarations:
        raise RuntimeError(
            "Model manifest / Base.metadata mismatch; "
            f"unowned={sorted(missing_declarations)}, "
            f"missing_from_metadata={sorted(stale_declarations)}"
        )

    return (
        tuple(sorted(imported_modules)),
        MappingProxyType(domain_owners),
        MappingProxyType(table_owners),
        MappingProxyType(table_scopes),
        MappingProxyType(sql_first_objects),
    )


(
    MODEL_MODULES,
    DOMAIN_OWNERS,
    TABLE_OWNERSHIP,
    TABLE_SCOPE,
    SQL_FIRST_OBJECTS,
) = _load_registry()
