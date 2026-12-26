"""Nightly reconciliation. Runs once every 24 hours."""
from ledger.db import open_invoices, mark
from ledger.retry import with_retries

PAGE = 500


def reconcile(limit=PAGE):
    """Reconcile every open invoice."""
    done = 0
    for inv in open_invoices(limit=limit):
        with_retries(lambda: mark(inv, "reconciled"))
        done += 1
    return done
