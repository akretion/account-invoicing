Assign the *Reset to Draft* group to the users allowed to reset invoices and
refunds to draft (Settings > Users & Companies > Users, or the *Reset to
Draft* checkbox of the *Accounting* access rights in the user form). The
group is not given to anyone on installation, not even to the accounting
administrators.

Users outside the group no longer see the *Reset to Draft* button on customer
invoices, vendor bills, credit notes and vendor refunds, while journal
entries and the other move types keep the standard behaviour. The move can
still be reset to draft through other means (RPC, import, server action).
