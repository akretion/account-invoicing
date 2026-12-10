The **Renegotiate Installments** button is available on posted invoices and
bills, as long as at least one installment is not fully paid.

The wizard lists the unpaid installments. Change their due dates, their
amounts, or add/remove installments, then apply. The invoice total must
remain unchanged: the button is only available once the difference is zero.

Two behaviours:

- Changing **only the due dates** updates the existing journal items. This
  works even when an installment is already (partially) paid, and it keeps
  the reconciliations and the numbering of the journal items.
- Changing **the amounts or the number of installments** re-creates the
  journal items. Installments that are already (partially) reconciled have
  to be unreconciled first, as the reconciliation is linked to a journal
  item that no longer exists afterwards. It is also impossible in a journal
  protected against inalterability (hash chain), where the journal items of
  a posted entry cannot be deleted at all.
- An early payment discount is refused to be re-created, because the discount
  is stored on the installment itself and would be lost. Either record another
  payment term on the invoice first, or only change the due dates.

A new payment term can be selected to regenerate the installments from it,
starting from the invoice date or from any other date.

Note that the **Due Date** field of the invoice is recomputed from the
installments, so it follows the last one after the renegotiation.

The fiscal lock dates only protect the amounts: the due dates of an invoice
of a closed period can be renegotiated, as the due date is not part of the
accounting data locked by the period.
Changing the amounts or the number of installments of such an invoice is
however refused, as the journal items are re-created.
