"""Domain-owned ORM and SQL-first ownership manifest for organizations."""

DOMAIN_KEY = "organizations"
ACCOUNTABLE_DOMAIN_OWNER = "Platform Organizations and Tenancy"
MODEL_MODULES = ("app.domains.organizations.models",)
OWNED_TABLES = frozenset({
    "public.organizations",
    "public.organization_memberships",
    "public.organization_invitations",
})
TABLE_SCOPE = {
    "public.organizations": "organization_root",
    "public.organization_memberships": "organization",
    "public.organization_invitations": "organization",
}
SQL_FIRST_OBJECTS = {

}
