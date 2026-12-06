"""Enforce balanced, immutable and reversible double-entry ledger postings.

Revision ID: 0030_ledger_integrity
Revises: 0029_geo_pub_expiry
"""
import sqlalchemy as sa
from alembic import op

revision = "0030_ledger_integrity"
down_revision = "0029_geo_pub_expiry"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ledger_transactions",
        sa.Column("reverses_transaction_id", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_ledger_transactions_reverses_transaction",
        "ledger_transactions",
        "ledger_transactions",
        ["reverses_transaction_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(
        "uq_ledger_transactions_reverses_transaction",
        "ledger_transactions",
        ["reverses_transaction_id"],
    )
    op.create_check_constraint(
        "ck_ledger_transactions_not_self_reversing",
        "ledger_transactions",
        "reverses_transaction_id IS NULL OR reverses_transaction_id <> id",
    )

    op.execute("""
CREATE OR REPLACE FUNCTION public.guard_ledger_transaction_write()
RETURNS trigger
LANGUAGE plpgsql
AS $ledger_transaction_guard$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'posted' THEN
            RAISE EXCEPTION 'ledger transactions must be created in posted state';
        END IF;
        RETURN NEW;
    END IF;

    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'ledger transactions are append-only';
    END IF;

    IF OLD.status <> 'posted' OR NEW.status <> 'reversed' THEN
        RAISE EXCEPTION 'the only permitted ledger transaction update is posted to reversed';
    END IF;

    IF (
        NEW.id,
        NEW.reference,
        NEW.idempotency_key,
        NEW.transaction_type,
        NEW.amount_minor_units,
        NEW.currency_code,
        NEW.description,
        NEW.external_reference,
        NEW.created_at,
        NEW.posted_at,
        NEW.reverses_transaction_id
    ) IS DISTINCT FROM (
        OLD.id,
        OLD.reference,
        OLD.idempotency_key,
        OLD.transaction_type,
        OLD.amount_minor_units,
        OLD.currency_code,
        OLD.description,
        OLD.external_reference,
        OLD.created_at,
        OLD.posted_at,
        OLD.reverses_transaction_id
    ) THEN
        RAISE EXCEPTION 'ledger transaction fields are immutable';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.ledger_transactions reversal
        WHERE reversal.reverses_transaction_id = OLD.id
          AND reversal.status = 'posted'
    ) THEN
        RAISE EXCEPTION 'a transaction cannot be reversed without a posted compensating transaction';
    END IF;
    RETURN NEW;
END;
$ledger_transaction_guard$
""")
    op.execute("""
CREATE TRIGGER trg_ledger_transaction_immutable
BEFORE INSERT OR UPDATE OR DELETE ON public.ledger_transactions
FOR EACH ROW EXECUTE FUNCTION public.guard_ledger_transaction_write()
""")

    op.execute("""
CREATE OR REPLACE FUNCTION public.reject_ledger_posting_mutation()
RETURNS trigger
LANGUAGE plpgsql
AS $ledger_posting_guard$
BEGIN
    RAISE EXCEPTION 'ledger postings are append-only';
END;
$ledger_posting_guard$
""")
    op.execute("""
CREATE TRIGGER trg_ledger_posting_immutable
BEFORE UPDATE OR DELETE ON public.ledger_postings
FOR EACH ROW EXECUTE FUNCTION public.reject_ledger_posting_mutation()
""")

    op.execute("""
CREATE OR REPLACE FUNCTION public.enforce_ledger_transaction_integrity()
RETURNS trigger
LANGUAGE plpgsql
AS $ledger_integrity$
DECLARE
    v_transaction_id uuid;
    v_amount bigint;
    v_currency varchar(3);
    v_status varchar(16);
    v_reverses_transaction_id uuid;
    v_debits bigint;
    v_credits bigint;
    v_posting_count integer;
    v_currency_mismatches integer;
    v_inactive_accounts integer;
    v_account_id uuid;
    v_normal_balance varchar(6);
    v_allow_negative boolean;
    v_account_status varchar(16);
    v_account_balance bigint;
    v_original_status varchar(16);
    v_original_reverses uuid;
BEGIN
    IF TG_TABLE_NAME = 'ledger_postings' THEN
        IF TG_OP = 'DELETE' THEN
            v_transaction_id := OLD.transaction_id;
        ELSE
            v_transaction_id := NEW.transaction_id;
        END IF;
    ELSE
        IF TG_OP = 'DELETE' THEN
            v_transaction_id := OLD.id;
        ELSE
            v_transaction_id := NEW.id;
        END IF;
    END IF;

    SELECT amount_minor_units, currency_code, status, reverses_transaction_id
    INTO v_amount, v_currency, v_status, v_reverses_transaction_id
    FROM public.ledger_transactions
    WHERE id = v_transaction_id;
    IF NOT FOUND THEN
        RETURN NULL;
    END IF;

    SELECT
        count(*)::integer,
        COALESCE(sum(p.amount_minor_units) FILTER (WHERE p.side = 'debit'), 0),
        COALESCE(sum(p.amount_minor_units) FILTER (WHERE p.side = 'credit'), 0),
        count(*) FILTER (WHERE a.currency_code <> v_currency)::integer,
        count(*) FILTER (WHERE a.status <> 'active')::integer
    INTO
        v_posting_count, v_debits, v_credits,
        v_currency_mismatches, v_inactive_accounts
    FROM public.ledger_postings p
    JOIN public.ledger_accounts a ON a.id = p.account_id
    WHERE p.transaction_id = v_transaction_id;

    IF v_posting_count < 2
       OR v_debits <> v_credits
       OR v_debits <> v_amount
       OR v_currency_mismatches <> 0
       OR v_inactive_accounts <> 0 THEN
        RAISE EXCEPTION
            'ledger transaction % must have at least two active same-currency postings with equal debit, credit and transaction amount',
            v_transaction_id;
    END IF;

    -- Lock account rows in deterministic order and verify the resulting
    -- normal-balance position, including this transaction's postings.
    FOR v_account_id IN
        SELECT DISTINCT p.account_id
        FROM public.ledger_postings p
        WHERE p.transaction_id = v_transaction_id
        ORDER BY p.account_id
    LOOP
        SELECT normal_balance, allow_negative, status
        INTO v_normal_balance, v_allow_negative, v_account_status
        FROM public.ledger_accounts
        WHERE id = v_account_id
        FOR UPDATE;

        SELECT COALESCE(sum(
            CASE WHEN p.side = v_normal_balance
                 THEN p.amount_minor_units
                 ELSE -p.amount_minor_units
            END
        ), 0)
        INTO v_account_balance
        FROM public.ledger_postings p
        WHERE p.account_id = v_account_id;

        IF v_account_status <> 'active' THEN
            RAISE EXCEPTION 'ledger account % is not active', v_account_id;
        END IF;
        IF NOT v_allow_negative AND v_account_balance < 0 THEN
            RAISE EXCEPTION 'ledger account % would have a negative normal balance', v_account_id;
        END IF;
    END LOOP;

    IF v_reverses_transaction_id IS NOT NULL THEN
        SELECT status, reverses_transaction_id
        INTO v_original_status, v_original_reverses
        FROM public.ledger_transactions
        WHERE id = v_reverses_transaction_id;

        IF v_original_status IS DISTINCT FROM 'reversed'
           OR v_original_reverses IS NOT NULL THEN
            RAISE EXCEPTION 'a reversal must reference an original posted transaction marked reversed';
        END IF;

        IF EXISTS (
            SELECT account_id, side, amount_minor_units
            FROM public.ledger_postings
            WHERE transaction_id = v_transaction_id
            EXCEPT
            SELECT account_id,
                   (CASE WHEN side = 'debit' THEN 'credit' ELSE 'debit' END)::varchar(6),
                   amount_minor_units
            FROM public.ledger_postings
            WHERE transaction_id = v_reverses_transaction_id
        ) OR EXISTS (
            SELECT account_id,
                   (CASE WHEN side = 'debit' THEN 'credit' ELSE 'debit' END)::varchar(6),
                   amount_minor_units
            FROM public.ledger_postings
            WHERE transaction_id = v_reverses_transaction_id
            EXCEPT
            SELECT account_id, side, amount_minor_units
            FROM public.ledger_postings
            WHERE transaction_id = v_transaction_id
        ) THEN
            RAISE EXCEPTION 'reversal postings must exactly invert the original transaction';
        END IF;
    END IF;

    IF v_status = 'reversed' AND NOT EXISTS (
        SELECT 1 FROM public.ledger_transactions reversal
        WHERE reversal.reverses_transaction_id = v_transaction_id
    ) THEN
        RAISE EXCEPTION 'a reversed transaction must have one compensating transaction';
    END IF;
    IF v_status <> 'reversed' AND EXISTS (
        SELECT 1 FROM public.ledger_transactions reversal
        WHERE reversal.reverses_transaction_id = v_transaction_id
    ) THEN
        RAISE EXCEPTION 'an original transaction with a compensating entry must be marked reversed';
    END IF;

    RETURN NULL;
END;
$ledger_integrity$
""")
    op.execute("""
CREATE CONSTRAINT TRIGGER trg_ledger_transaction_integrity
AFTER INSERT OR UPDATE ON public.ledger_transactions
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION public.enforce_ledger_transaction_integrity()
""")
    op.execute("""
CREATE CONSTRAINT TRIGGER trg_ledger_posting_integrity
AFTER INSERT ON public.ledger_postings
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION public.enforce_ledger_transaction_integrity()
""")


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_ledger_posting_integrity ON public.ledger_postings")
    op.execute("DROP TRIGGER IF EXISTS trg_ledger_transaction_integrity ON public.ledger_transactions")
    op.execute("DROP TRIGGER IF EXISTS trg_ledger_posting_immutable ON public.ledger_postings")
    op.execute("DROP TRIGGER IF EXISTS trg_ledger_transaction_immutable ON public.ledger_transactions")
    op.execute("DROP FUNCTION IF EXISTS public.enforce_ledger_transaction_integrity()")
    op.execute("DROP FUNCTION IF EXISTS public.reject_ledger_posting_mutation()")
    op.execute("DROP FUNCTION IF EXISTS public.guard_ledger_transaction_write()")
    op.drop_constraint(
        "ck_ledger_transactions_not_self_reversing",
        "ledger_transactions",
        type_="check",
    )
    op.drop_constraint(
        "uq_ledger_transactions_reverses_transaction",
        "ledger_transactions",
        type_="unique",
    )
    op.drop_constraint(
        "fk_ledger_transactions_reverses_transaction",
        "ledger_transactions",
        type_="foreignkey",
    )
    op.drop_column("ledger_transactions", "reverses_transaction_id")
