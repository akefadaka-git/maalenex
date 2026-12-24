# ruff: noqa: I001
"""Safety tests for the C3 deletion-intent migration downgrade guard."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest


MIGRATION_PATH = (
    Path(__file__).parents[1]
    / "migrations"
    / "versions"
    / "0031_cargo_deletion_execution_intents.py"
)
SPEC = spec_from_file_location("c3_deletion_intent_migration", MIGRATION_PATH)
MIGRATION = module_from_spec(SPEC)
SPEC.loader.exec_module(MIGRATION)


def test_downgrade_refuses_to_drop_nonempty_execution_ledger(monkeypatch):
    class Result:
        def scalar_one(self):
            return 1

    class Bind:
        def execute(self, statement):
            assert "COUNT(*)" in str(statement)
            return Result()

    monkeypatch.setattr(MIGRATION.op, "get_bind", lambda: Bind())
    monkeypatch.setattr(
        MIGRATION.op,
        "drop_index",
        lambda *args, **kwargs: pytest.fail("ledger indexes must remain intact"),
    )
    with pytest.raises(RuntimeError, match="Refusing to drop the C3 deletion execution ledger"):
        MIGRATION.downgrade()
