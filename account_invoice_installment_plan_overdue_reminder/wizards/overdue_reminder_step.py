# Copyright 2026 Akretion France (http://www.akretion.com/)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from collections import defaultdict

from odoo import models


class OverdueReminderStep(models.TransientModel):
    _inherit = "overdue.reminder.step"

    def total_residual(self):
        """Total of the amounts to remind, per currency.

        The amount due of the invoice is the one of the installment plan when
        there is one: it replaces the residual amount of the invoice.
        """
        self.ensure_one()
        res = defaultdict(float)
        for inv in self.invoice_ids:
            res[inv.currency_id] += inv.installment_amount_due * (
                inv.move_type == "out_refund" and -1 or 1
            )
        return res.items()
