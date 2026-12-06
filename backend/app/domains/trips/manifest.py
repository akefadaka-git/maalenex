"""Domain-owned ORM and SQL-first ownership manifest for trips."""

DOMAIN_KEY = "trips"
ACCOUNTABLE_DOMAIN_OWNER = "Operations and Trips"
MODEL_MODULES = ("app.domains.trips.models",)
OWNED_TABLES = frozenset({
    "public.schedules",
    "public.trips",
    "public.trip_seats",
})
TABLE_SCOPE = {
    "public.schedules": "organization",
    "public.trips": "organization",
    "public.trip_seats": "organization",
}
SQL_FIRST_OBJECTS = {

}
