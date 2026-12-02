"""Domain-owned ORM and SQL-first ownership manifest for bookings."""

DOMAIN_KEY = "bookings"
ACCOUNTABLE_DOMAIN_OWNER = "Passenger Booking"
MODEL_MODULES = ("app.domains.bookings.models",)
OWNED_TABLES = frozenset({
    "public.booking_contacts",
    "public.passengers",
    "public.bookings",
    "public.booking_passengers",
    "public.seat_holds",
    "public.seat_allocations",
    "public.booking_fare_snapshots",
    "public.idempotency_records",
    "public.booking_access_challenges",
    "public.guest_access_rate_limits",
})
TABLE_SCOPE = {
    "public.booking_contacts": "booking_contact",
    "public.passengers": "booking_participant",
    "public.bookings": "booking",
    "public.booking_passengers": "booking",
    "public.seat_holds": "trip",
    "public.seat_allocations": "trip",
    "public.booking_fare_snapshots": "booking",
    "public.idempotency_records": "principal_operation",
    "public.booking_access_challenges": "booking_access",
    "public.guest_access_rate_limits": "system_rate_limit",
}
SQL_FIRST_OBJECTS = {

}
