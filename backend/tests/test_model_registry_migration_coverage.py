from app.db import model_registry
from app.db.base import Base


def test_all_migration_backed_application_tables_are_registered():
    expected = {
        "ledger_accounts",
        "ledger_transactions",
        "cargo_consignments",
        "cargo_dispatches",
        "cargo_tracking_events",
        "carrier_operational_profiles",
        "cargo_delivery_proofs",
        "cargo_exception_cases",
        "cargo_delivery_evidence",
        "cargo_delivery_evidence_holds",
        "cargo_delivery_evidence_deletion_requests",
        "cargo_delivery_evidence_access_grants",
        "cargo_delivery_evidence_retention_policies",
        "cargo_delivery_evidence_rights_requests",
        "cargo_delivery_evidence_classifications",
        "cargo_delivery_evidence_retention_assessments",
        "cargo_delivery_evidence_copy_inventory",
        "cargo_delivery_evidence_tombstones",
        "cargo_delivery_evidence_destruction_certificates",
        "notification_outbox_events",
        "notification_delivery_attempts",
        "notification_channel_consents",
        "ledger_postings",
        "passenger_accounts",
        "passenger_credentials",
        "passenger_sessions",
        "passenger_login_attempts",
        "passenger_support_cases",
        "passenger_reports",
        "passenger_report_attachments",
        "passenger_notifications",
        "passenger_notification_preferences",
        "scheduler_leases",
        "scheduler_runs",
        "vehicle_compliance_documents",
        "trip_operational_exceptions",
    }
    assert expected <= set(Base.metadata.tables)


def test_post_migration_columns_are_registered():
    expected_columns = {
        "bookings": {"passenger_account_id"},
        "locations": {"latitude", "longitude", "coordinate_source"},
        "routes": {"geometry", "geometry_source"},
        "seat_layout_versions": {"geometry_metadata"},
    }
    for table_name, columns in expected_columns.items():
        assert columns <= set(Base.metadata.tables[table_name].columns.keys())


def test_booking_owner_foreign_key_preserves_nullable_ownership():
    column = Base.metadata.tables["bookings"].c.passenger_account_id
    assert column.nullable is True
    foreign_key = next(iter(column.foreign_keys))
    assert foreign_key.target_fullname == "passenger_accounts.id"
    assert foreign_key.ondelete == "SET NULL"


def test_migration_backed_application_indexes_are_registered():
    booking_indexes = {
        index.name for index in Base.metadata.tables["bookings"].indexes
    }
    ledger_indexes = {
        index.name for index in Base.metadata.tables["ledger_accounts"].indexes
    }
    assert "ix_bookings_status_expires_at" in booking_indexes
    assert "uq_passenger_wallet_owner_currency" in ledger_indexes


def test_domain_manifests_own_every_registered_table_exactly_once():
    actual = {
        f"{table.schema or 'public'}.{table.name}"
        for table in Base.metadata.tables.values()
    }
    assert actual == set(model_registry.TABLE_OWNERSHIP)
    assert set(model_registry.TABLE_SCOPE) == actual
    assert set(model_registry.DOMAIN_OWNERS) == {
        "audit",
        "bookings",
        "cargo",
        "notifications",
        "catalog",
        "fares",
        "fleet",
        "geo",
        "identity",
        "ledger",
        "location",
        "mitp",
        "move",
        "organizations",
        "passengers",
        "platform",
        "reservations",
        "scheduler",
        "support",
        "trips",
    }


def test_model_modules_are_unique_and_deterministically_ordered():
    assert model_registry.MODEL_MODULES == tuple(sorted(set(model_registry.MODEL_MODULES)))
    assert len(model_registry.MODEL_MODULES) == 22


def test_sql_first_objects_are_explicit_and_separate_from_orm_metadata():
    assert "public.tracking_devices" in model_registry.SQL_FIRST_OBJECTS
    assert "public.vehicle_device_assignments" in model_registry.SQL_FIRST_OBJECTS
    assert "public.vehicle_telemetry" in model_registry.SQL_FIRST_OBJECTS
    assert "geo.*" in model_registry.SQL_FIRST_OBJECTS
    assert "public.tracking_devices" not in model_registry.TABLE_OWNERSHIP
