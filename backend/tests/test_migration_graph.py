from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def migration_scripts() -> ScriptDirectory:
    config_path = Path(__file__).resolve().parents[1] / "alembic.ini"
    config = Config(str(config_path))
    config.set_main_option("script_location", str(config_path.parent / "migrations"))
    return ScriptDirectory.from_config(config)


def test_consolidated_migration_history_has_one_head() -> None:
    assert migration_scripts().get_heads() == ["0035_cargo_recovery_auditor_role"]


def test_ledger_integrity_follows_publication_expiry():
    ledger = migration_scripts().get_revision("0030_ledger_integrity")
    assert ledger is not None
    assert ledger.down_revision == "0029_geo_pub_expiry"


def test_platform_move_stream_joins_the_iroka_enabled_gis_head():
    merge = migration_scripts().get_revision("0025_merge_gis_platform")
    assert merge is not None
    assert merge.down_revision == (
        "0025_geo_iroka_public_evidence",
        "0015_move_ride_service_areas",
    )


def test_iroka_evidence_migration_follows_provenance_and_licensing():
    evidence = migration_scripts().get_revision("0025_geo_iroka_public_evidence")
    assert evidence is not None
    assert evidence.down_revision == "0024_geo_provenance_licensing"


def test_platform_service_chain_starts_at_shared_foundation():
    platform = migration_scripts().get_revision("0008_platform_service_registry")
    assert platform is not None
    assert platform.down_revision == "0007_operator_invites_support"


def test_move_service_area_revision_follows_move_rides():
    move = migration_scripts().get_revision("0015_move_ride_service_areas")
    assert move is not None
    assert move.down_revision == "0014_move_rides"


def test_cargo_stream_starts_from_passenger_koybe_point():
    cargo = migration_scripts().get_revision("0019_cargo_consignments")
    assert cargo is not None
    assert cargo.down_revision == "0018_koybe_boarding_point"


def test_cargo_replacement_revision_follows_hold_review():
    replacement = migration_scripts().get_revision("0024_cargo_retention_replacement")
    assert replacement is not None
    assert replacement.down_revision == "0023_evidence_hold_review"


def test_notification_outbox_revision_follows_the_global_merge():
    outbox = migration_scripts().get_revision("0027_notification_outbox")
    assert outbox is not None
    assert outbox.down_revision == "0026_merge_three_streams"


def test_mitp_runtime_security_follows_notification_outbox():
    runtime = migration_scripts().get_revision("0028_mitp_runtime_security")
    assert runtime is not None
    assert runtime.down_revision == "0027_notification_outbox"


def test_publication_expiry_and_attribution_follow_mitp_runtime_security():
    publication = migration_scripts().get_revision("0029_geo_pub_expiry")
    assert publication is not None
    assert publication.down_revision == "0028_mitp_runtime_security"


def test_final_merge_joins_platform_and_cargo_streams():
    merge = migration_scripts().get_revision("0026_merge_three_streams")
    assert merge is not None
    assert merge.down_revision == (
        "0025_merge_gis_platform",
        "0024_cargo_retention_replacement",
    )


def test_merge_revision_preserves_both_stream_heads() -> None:
    merge = migration_scripts().get_revision("0019_merge_passenger_mitp")
    assert merge is not None
    assert merge.down_revision == (
        "0018_koybe_boarding_point",
        "0008_mitp_tracking",
    )


def test_canonical_postgis_schema_follows_the_merge_revision() -> None:
    spatial = migration_scripts().get_revision("0020_canonical_postgis_schema")
    assert spatial is not None
    assert spatial.down_revision == "0019_merge_passenger_mitp"


def test_mitp_backfill_follows_canonical_geo_schema() -> None:
    backfill = migration_scripts().get_revision("0021_mitp_tracking_to_geo")
    assert backfill is not None
    assert backfill.down_revision == "0020_canonical_postgis_schema"


def test_publication_views_follow_mitp_backfill() -> None:
    publication = migration_scripts().get_revision("0022_geo_publication_views")
    assert publication is not None
    assert publication.down_revision == "0021_mitp_tracking_to_geo"


def test_tenant_rls_follows_publication_views() -> None:
    rls = migration_scripts().get_revision("0023_geo_tenant_rls_permissions")
    assert rls is not None
    assert rls.down_revision == "0022_geo_publication_views"


def test_cargo_recovery_auditor_role_follows_rate_limit_migration():
    role = migration_scripts().get_revision("0035_cargo_recovery_auditor_role")
    assert role is not None
    assert role.down_revision == "0034_cargo_recovery_rate_limit"
