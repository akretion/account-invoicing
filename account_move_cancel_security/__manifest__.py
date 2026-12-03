# Copyright 2026 Akretion
# @author Benoît Guillot <benoit.guillot@akretion.com>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

{
    "name": "Account Move Cancel Security",
    "summary": "Restrict cancelling invoices and refunds to a dedicated group",
    "version": "18.0.1.0.0",
    "author": "Akretion, Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/account-invoicing",
    "category": "Accounting",
    "license": "AGPL-3",
    "depends": ["account"],
    "data": [
        "security/account_move_cancel_security.xml",
        "views/account_move_views.xml",
    ],
    "installable": True,
}
