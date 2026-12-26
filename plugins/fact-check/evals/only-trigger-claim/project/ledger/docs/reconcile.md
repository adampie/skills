# Reconciliation

The reconciler runs once every 24 hours, from a cron at 02:00 UTC, and nothing else triggers it.
Each run processes every open invoice.
A failed invoice is retried up to 3 times.
Invoices are never deleted by the reconciler.
