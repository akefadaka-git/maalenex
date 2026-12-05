"""Domain-owned ORM and SQL-first ownership manifest for identity."""

DOMAIN_KEY = "identity"
ACCOUNTABLE_DOMAIN_OWNER = "Platform Identity and Trust"
MODEL_MODULES = ("app.domains.identity.accounts", "app.domains.identity.models")
OWNED_TABLES = frozenset({
    "public.platform_accounts",
    "public.account_identifiers",
    "public.account_credentials",
    "public.account_service_role_assignments",
    "public.trust_verification_cases",
    "public.trust_evidence",
    "public.trust_review_events",
    "public.account_sessions",
    "public.account_challenges",
    "public.account_login_attempts",
    "public.account_challenge_requests",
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
    "public.platform_accounts": "platform_account",
    "public.account_identifiers": "platform_account",
    "public.account_credentials": "platform_account",
    "public.account_service_role_assignments": "organization_service_role",
    "public.trust_verification_cases": "platform_account",
    "public.trust_evidence": "platform_account",
    "public.trust_review_events": "platform_account",
    "public.account_sessions": "platform_account",
    "public.account_challenges": "platform_account",
    "public.account_login_attempts": "platform_account",
    "public.account_challenge_requests": "platform_account",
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
