By default, every user allowed to manage invoices can reset a posted
customer invoice, vendor bill or refund to draft from the form view, as long
as the journal is not restricted.

This module adds a **Reset to Draft** security group: for invoices and
refunds (customer invoices, vendor bills, credit notes and vendor refunds),
the *Reset to Draft* button is only displayed to members of that group. The
group is not assigned to anyone on installation: it has to be given to the
users allowed to reset invoices and refunds to draft. Journal entries and
the other move types keep the standard button.

The restriction is implemented by overriding the computed field
`show_reset_to_draft_button` of `account.move`, i.e. **in the view only, on
purpose**. It is a usability guard for everyday use, not an access rule: a
user outside the group can still reset a move to draft through
JSON-RPC/XML-RPC, an import, a server action or the ORM (`button_draft`). A
hard restriction would need record rules or an approval workflow; this module
deliberately stays simple.
