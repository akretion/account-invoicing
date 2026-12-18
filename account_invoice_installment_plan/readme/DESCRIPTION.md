This module lets you define an **installment plan** on a posted invoice:
a list of due dates and amounts, in the currency of the invoice, which
replaces the single due date of the invoice.

The plan is stored next to the invoice, it does not create additional
receivable journal items: the invoice keeps its unique receivable journal
item, which is what most accounting teams are used to.

Each installment is flagged as **paid** from the reconciliation of the
invoice: the amount already paid is allocated to the installments in
chronological order, and an installment that is only partially paid is
considered as not paid.

The **Due Date** of the invoice is recomputed from the plan: it is the due
date of the next unpaid installment. The due date of the receivable journal
item is aligned on the last installment of the plan.
