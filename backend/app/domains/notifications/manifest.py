"""Domain-owned manifest for notification orchestration and delivery."""
DOMAIN_KEY = "notifications"
ACCOUNTABLE_DOMAIN_OWNER = "Platform Notifications"
MODEL_MODULES = ("app.domains.notifications.models",)
OWNED_TABLES = frozenset({
    "public.notification_outbox_events",
    "public.notification_delivery_attempts",
    "public.notification_channel_consents",
})
TABLE_SCOPE = {
    "public.notification_outbox_events": "recipient_and_optional_organization",
    "public.notification_delivery_attempts": "outbox_event",
    "public.notification_channel_consents": "recipient_principal",
}
SQL_FIRST_OBJECTS = {}
