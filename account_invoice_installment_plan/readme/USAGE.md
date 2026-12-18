On a posted customer invoice with a single receivable journal item, use the
**Installment Plan** button to open the wizard:

- the total of the installments must be equal to the total amount of the
  invoice, and the due dates must be in ascending order;
- when the invoice is already partially paid, the wizard pre-fills the
  amount already paid on a first installment due at the current due date of
  the invoice: the past stays in place and only the remaining amount has to
  be scheduled.

Once applied:

- the **Due Date** of the invoice becomes the due date of the next unpaid
  installment;
- the due date of the receivable journal item becomes the due date of the
  last installment;
- the amount due of the invoice is computed from the installments already
  due, minus the payments allocated to them (an installment partially paid
  is reported as not paid, but the paid part is not claimed twice).

Deleting all the installments in the wizard removes the plan and puts the
standard due dates back.

The change of the plan is logged in the chatter of the invoice.
