This module allows renegotiating the payment installments of a posted
invoice without having to reset it to draft.

Once an invoice is posted, its payment terms are frozen: the only way to
change a due date is to reset the invoice to draft, which renumbers it and
breaks the audit trail. This module adds a wizard to renegotiate the
installments in place, from the invoice form view.

Features:

  - Change the due dates of the installments of a posted invoice
  - Change their amounts, or the number of installments, while keeping the
    invoice total unchanged
  - Re-generate all the installments from a payment term
  - Log the previous and the new installments in the invoice's chatter

Origin
------

Extracted from `l10n_br_account_renegotiation
<https://github.com/OCA/l10n-brazil/tree/18.0/l10n_br_account_renegotiation>`_,
which keeps the Brazilian specificities (payment modes, bank payment order
life cycle) and is built on top of the bank-payment modules.
