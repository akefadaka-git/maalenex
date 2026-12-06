"""Domain-owned ORM and SQL-first ownership manifest for passengers."""

DOMAIN_KEY = "passengers"
ACCOUNTABLE_DOMAIN_OWNER = "Passenger Identity and Engagement"
MODEL_MODULES = ("app.domains.passengers.models",)
OWNED_TABLES = frozenset({
    "public.passenger_accounts",
    "public.passenger_credentials",
    "public.passenger_sessions",
    "public.passenger_login_attempts",
    "public.passenger_support_cases",
    "public.passenger_reports",
    "public.passenger_report_attachments",
    "public.passenger_notifications",
    "public.passenger_notification_preferences",
})
TABLE_SCOPE = {
    "public.passenger_accounts": "passenger",
    "public.passenger_credentials": "passenger",
    "public.passenger_sessions": "passenger",
    "public.passenger_login_attempts": "passenger",
    "public.passenger_support_cases": "passenger",
    "public.passenger_reports": "passenger",
    "public.passenger_report_attachments": "passenger",
    "public.passenger_notifications": "passenger",
    "public.passenger_notification_preferences": "passenger",
}
SQL_FIRST_OBJECTS = {

}
