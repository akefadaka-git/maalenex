"""Domain-owned ORM and SQL-first ownership manifest for ledger."""

DOMAIN_KEY = "ledger"
ACCOUNTABLE_DOMAIN_OWNER = "Finance Ledger"
MODEL_MODULES = ("app.domains.ledger.models",)
OWNED_TABLES = frozenset({
    "public.ledger_accounts",
    "public.ledger_transactions",
    "public.ledger_postings",
})
TABLE_SCOPE = {
    "public.ledger_accounts": "account_owner",
    "public.ledger_transactions": "account_owner",
    "public.ledger_postings": "account_owner",
}
SQL_FIRST_OBJECTS = {

}
