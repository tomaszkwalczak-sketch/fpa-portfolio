"""Maintenance helper for the invoice triggers (migration V011).

The triggers on ap.Invoice and ap.InvoiceLine stop every change to a non-draft invoice, except from the three posting
procedures. The seed loaders and the test clean-up are maintenance tools run by db_owner, and they have to delete invoices
that were posted. They do it inside this context manager, which switches the two triggers off for the length of the block
and always switches them on again (DISABLE/ENABLE TRIGGER are transactional, so a rollback restores them too).
Never use this from an application.
"""

from __future__ import annotations

import contextlib

INVOICE_TRIGGERS = ("[ap].[Invoice]", "[ap].[InvoiceLine]")


@contextlib.contextmanager
def invoice_triggers_disabled(connection):
    cursor = connection.cursor()
    for table in INVOICE_TRIGGERS:
        cursor.execute(f"DISABLE TRIGGER ALL ON {table}")
    try:
        yield cursor
    finally:
        for table in INVOICE_TRIGGERS:
            cursor.execute(f"ENABLE TRIGGER ALL ON {table}")
