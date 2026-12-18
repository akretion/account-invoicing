This module makes the overdue reminders of the module *Overdue Invoice
Reminder* use the installment plan of the invoice (see the module *Account
Invoice Installment Plan*), instead of the residual amount of the invoice.

The **Due Date** of the invoice being the due date of the next unpaid
installment, the reminder is triggered and the invoices are selected as
expected by the reminder module.

The amount shown by the reminders (in the wizard, the e-mail and the letter)
is the amount of the installments already due, which falls back to the
residual amount of the invoice when no installment plan is defined.
