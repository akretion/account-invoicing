# Copyright 2026 Akretion France (http://www.akretion.com/)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models
from odoo.tools import frozendict
from odoo.tools.misc import format_amount, format_date


class AccountMove(models.Model):
    _inherit = "account.move"

    installment_ids = fields.One2many(
        comodel_name="account.move.installment",
        inverse_name="move_id",
        string="Installments",
        copy=False,
    )
    can_manage_installment_plan = fields.Boolean(
        compute="_compute_can_manage_installment_plan",
        help="Technical field telling whether the installment plan wizard is "
        "available on the invoice.",
    )
    installment_amount_due = fields.Monetary(
        string="Overdue Amount",
        compute="_compute_installment_amount_due",
        currency_field="currency_id",
        help="Amount of the installments already due and not covered by the "
        "payments received. Falls back to the residual amount of the invoice "
        "when no installment plan is defined.",
    )

    @api.depends(
        "state",
        "move_type",
        "payment_state",
        "line_ids.account_id.account_type",
    )
    def _compute_can_manage_installment_plan(self):
        for move in self:
            receivable_lines = move._get_receivable_journal_items()
            move.can_manage_installment_plan = (
                move.state == "posted"
                and move.move_type == "out_invoice"
                and len(receivable_lines) == 1
                and move.payment_state in ("not_paid", "partial")
            )

    def _get_receivable_journal_items(self):
        self.ensure_one()
        return self.line_ids.filtered(
            lambda line: line.account_id.account_type == "asset_receivable"
        )

    @api.depends(
        "installment_ids.amount",
        "installment_ids.date_maturity",
        "installment_ids.paid",
        "amount_total",
        "amount_residual",
    )
    def _compute_installment_amount_due(self):
        today = fields.Date.context_today(self)
        for move in self:
            if not move.installment_ids:
                move.installment_amount_due = move.amount_residual
                continue
            allocation = move._get_installment_allocation()
            due = 0.0
            for line in move.installment_ids:
                if line.date_maturity <= today:
                    due += line.amount - allocation.get(line.id, 0.0)
            move.installment_amount_due = move.currency_id.round(due)

    def _get_installment_paid_amount(self):
        """Amount already paid on the invoice, in the invoice currency."""
        self.ensure_one()
        return self.amount_total - self.amount_residual

    def _get_installment_allocation(self):
        """Allocate the amount paid on the installments, oldest first.

        Return a dict {installment id: allocated amount}. A partially paid
        installment is not considered as paid, the remaining part of the
        payment being carried over to the next installment.
        """
        self.ensure_one()
        remaining = self._get_installment_paid_amount()
        allocation = {}
        for line in self.installment_ids:
            allocated = min(remaining, line.amount) if remaining > 0 else 0.0
            allocation[line.id] = allocated
            remaining -= allocated
        return allocation

    def _get_installment_plan_description(self):
        self.ensure_one()
        return ", ".join(
            f"{format_date(self.env, line.date_maturity)}: "
            f"{format_amount(self.env, line.amount, self.currency_id)}"
            for line in self.installment_ids
        )

    @api.depends("installment_ids.date_maturity", "installment_ids.paid")
    def _compute_invoice_date_due(self):
        res = super()._compute_invoice_date_due()
        for move in self:
            unpaid_dates = move.installment_ids.filtered(
                lambda line: not line.paid
            ).mapped("date_maturity")
            if unpaid_dates:
                move.invoice_date_due = min(unpaid_dates)
        return res

    @api.depends("installment_ids.date_maturity")
    def _compute_needed_terms(self):
        res = super()._compute_needed_terms()
        for move in self:
            if not move.installment_ids or move.invoice_payment_term_id:
                continue
            # Without payment term, `invoice_date_due` is the key of the
            # installments to synchronize. Use the last installment instead,
            # so that the core keeps the due date of the receivable journal
            # item on the last installment instead of realigning it on the
            # next unpaid one.
            last_date = max(move.installment_ids.mapped("date_maturity"))
            move.needed_terms = {
                frozendict({**key, "date_maturity": last_date}): values
                for key, values in move.needed_terms.items()
            }
        return res

    def _update_receivable_due_date(self):
        """Align the due date of the receivable journal item with the plan.

        The due date of the invoice is the next unpaid installment, while the
        due date of the receivable journal item is the last installment.
        """
        self.ensure_one()
        if not self.installment_ids:
            return
        receivable_lines = self._get_receivable_journal_items()
        if len(receivable_lines) == 1:
            receivable_lines.date_maturity = max(
                self.installment_ids.mapped("date_maturity")
            )

    def action_open_installment_plan_wizard(self):
        self.ensure_one()
        wizard = self.env["account.invoice.installment.plan.wizard"].create(
            {"move_id": self.id}
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Installment Plan"),
            "res_model": "account.invoice.installment.plan.wizard",
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }

    def _remove_installment_plan(self, old_description=None):
        """Remove the installment plan and put the standard due dates back."""
        self.ensure_one()
        if not self.installment_ids:
            return
        last_date = max(self.installment_ids.mapped("date_maturity"))
        if old_description is None:
            old_description = self._get_installment_plan_description() or _("none")
        self.installment_ids.unlink()
        # On unlink, the due date is recomputed from the payment term when
        # there is one. Without payment term, `invoice_date_due` is the key
        # the core uses to synchronize the receivable journal item: it cannot
        # be computed back from the journal items, so keep the due date of the
        # last installment of the removed plan.
        if not self.invoice_payment_term_id:
            self.invoice_date_due = last_date
        receivable_lines = self._get_receivable_journal_items()
        if len(receivable_lines) == 1:
            receivable_lines.date_maturity = self.invoice_date_due
        self.message_post(
            body=_(
                "Installment plan removed. Previous plan: %(old)s.",
                old=old_description,
            )
        )
