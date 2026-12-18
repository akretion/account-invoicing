# Copyright 2026 Akretion France (http://www.akretion.com/)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class AccountMoveInstallment(models.Model):
    _name = "account.move.installment"
    _description = "Invoice Installment"
    _order = "date_maturity, id"

    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Invoice",
        required=True,
        readonly=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        related="move_id.company_id",
        store=True,
        index=True,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="move_id.currency_id",
        readonly=True,
    )
    date_maturity = fields.Date(string="Due Date", required=True)
    amount = fields.Monetary(
        required=True,
        currency_field="currency_id",
    )
    paid = fields.Boolean(
        compute="_compute_paid",
        store=True,
        help="An installment is paid when the amount already paid on the "
        "invoice covers it entirely. A partially paid installment is not paid.",
    )

    @api.depends(
        "move_id.amount_total",
        "move_id.amount_residual",
        "move_id.installment_ids.amount",
        "move_id.installment_ids.date_maturity",
    )
    def _compute_paid(self):
        for line in self:
            currency = line.move_id.currency_id
            allocation = line.move_id._get_installment_allocation()
            line.paid = (
                currency.compare_amounts(allocation.get(line.id, 0.0), line.amount) >= 0
            )

    @api.constrains("move_id", "amount", "date_maturity")
    def _check_installment_plan(self):
        for move in self.move_id:
            lines = move.installment_ids
            currency = move.currency_id
            if any(currency.compare_amounts(line.amount, 0.0) <= 0 for line in lines):
                raise ValidationError(
                    _(
                        "The amount of the installments of %(move)s must be "
                        "strictly positive.",
                        move=move.display_name,
                    )
                )
            total = sum(lines.mapped("amount"))
            if currency.compare_amounts(total, move.amount_total):
                raise ValidationError(
                    _(
                        "The total amount of the installments of %(move)s must "
                        "be equal to the total amount of the invoice.",
                        move=move.display_name,
                    )
                )
            dates = lines.sorted("id").mapped("date_maturity")
            if dates != sorted(dates):
                raise ValidationError(
                    _(
                        "The due dates of the installments of %(move)s must be "
                        "in ascending order.",
                        move=move.display_name,
                    )
                )
