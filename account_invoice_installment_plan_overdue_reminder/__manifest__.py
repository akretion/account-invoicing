# Copyright 2026 Akretion France (http://www.akretion.com/)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

{
    "name": "Account Invoice Installment Plan - Overdue Reminder",
    "summary": "Use the installment plan amounts in the overdue reminders",
    "version": "18.0.1.0.0",
    "category": "Accounting",
    "license": "AGPL-3",
    "author": "Akretion, Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/account-invoicing",
    "maintainers": ["florian-dacosta"],
    "development_status": "Beta",
    "depends": [
        "account_invoice_installment_plan",
        "account_invoice_overdue_reminder",
    ],
    "data": [
        "views/overdue_reminder_views.xml",
    ],
    "post_init_hook": "post_init_hook",
    "installable": True,
    "auto_install": False,
}
