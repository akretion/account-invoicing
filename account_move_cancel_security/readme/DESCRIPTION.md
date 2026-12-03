By default, every user allowed to manage invoices can cancel customer
invoices, vendor bills and refunds from the form view.

This module adds a **Cancel Invoices** security group: for invoices and
refunds (customer invoices, vendor bills, credit notes and vendor refunds),
the *Cancel* button is only displayed to members of that group. Accounting
managers are members of the group by default. The other move types (journal
entries, receipts...) keep the standard button.

The restriction is implemented **in the view only, on purpose**. It is a
usability guard for everyday use, not an access rule: a user outside the
group can still cancel an invoice through JSON-RPC/XML-RPC, an import, a
server action or the ORM (`button_cancel` on `account.move`). A hard
restriction would need record rules or an approval workflow; this module
deliberately stays simple.
