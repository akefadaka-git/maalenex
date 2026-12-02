"""Domain-owned ORM and SQL-first ownership manifest for identity."""

DOMAIN_KEY = "identity"
ACCOUNTABLE_DOMAIN_OWNER = "Platform Identity and Trust"
MODEL_MODULES = ("app.domains.identity.models",)
OWNED_TABLES = frozenset({
    "public.staff_users",
    "public.staff_credentials",
    "public.staff_sessions",
    "public.access_roles",
    "public.access_permissions",
    "public.access_role_permissions",
    "public.access_role_assignments",
    "public.auth_login_attempts",
})
TABLE_SCOPE = {
    "public.staff_users": "platform_identity",
    "public.staff_credentials": "platform_identity",
    "public.staff_sessions": "platform_identity",
    "public.access_roles": "platform_identity",
    "public.access_permissions": "platform_identity",
    "public.access_role_permissions": "platform_identity",
    "public.access_role_assignments": "platform_identity",
    "public.auth_login_attempts": "platform_identity",
}
SQL_FIRST_OBJECTS = {

}
