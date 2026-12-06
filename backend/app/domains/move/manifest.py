"""Domain-owned ORM and SQL-first ownership manifest for Move."""
DOMAIN_KEY = "move"
ACCOUNTABLE_DOMAIN_OWNER = "Move Mobility Operations"
MODEL_MODULES = ("app.domains.move.models",)
OWNED_TABLES = frozenset({"public.move_rides"})
TABLE_SCOPE = {"public.move_rides": "passenger_driver_account"}
SQL_FIRST_OBJECTS = {}
