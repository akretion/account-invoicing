# Copyright 2025 Akretion - Raphael Valyi <raphael.valyi@akretion.com>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

{
    "name": "Account Invoice Installment Renegotiation",
    "summary": "Renegotiate the payment installments of a posted invoice",
    "version": "18.0.1.0.0",
    "category": "Accounting",
    "license": "AGPL-3",
    "author": "Akretion, Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/account-invoicing",
    "maintainers": ["florian-dacosta", "rvalyi"],
    "development_status": "Beta",
    "depends": [
        "account",
    ],
    # The Brazilian module still carries its own implementation of the
    # renegotiation: both modules may not be installed at the same time. This
    # exclusion has to be dropped as soon as l10n_br_account_renegotiation
    # depends on this generic module.
    "excludes": ["l10n_br_account_renegotiation"],
    "data": [
        "security/ir.model.access.csv",
        "wizards/installment_renegotiation_wizard_views.xml",
        "views/account_move_views.xml",
    ],
    "installable": True,
    "auto_install": False,
}
