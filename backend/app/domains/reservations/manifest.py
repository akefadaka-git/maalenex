"""Domain-owned ORM and SQL-first ownership manifest for reservations."""

DOMAIN_KEY = "reservations"
ACCOUNTABLE_DOMAIN_OWNER = "Booking Access and Reservation"
MODEL_MODULES = ("app.domains.reservations.models",)
OWNED_TABLES = frozenset({
    "public.reservation_references",
    "public.booking_access_grants",
})
TABLE_SCOPE = {
    "public.reservation_references": "booking",
    "public.booking_access_grants": "booking",
}
SQL_FIRST_OBJECTS = {

}
