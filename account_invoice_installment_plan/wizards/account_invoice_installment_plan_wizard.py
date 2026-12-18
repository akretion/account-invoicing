# Copyright 2026 Akretion France (http://www.akretion.com/)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError


class AccountInvoiceInstallmentPlanWizard(models.TransientModel):
    _name = "account.invoice.installment.plan.wizard"
    _description = "Invoice Installment Plan Wizard"

    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Invoice",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="move_id.currency_id",
        readonly=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        related="move_id.company_id",
        readonly=True,
    )
    line_ids = fields.One2many(
        comodel_name="account.invoice.installment.plan.wizard.line",
        inverse_name="wizard_id",
        string="Installments",
    )
    invoice_total = fields.Monetary(
        compute="_compute_totals",
        currency_field="currency_id",
    )
    paid_amount = fields.Monetary(
        compute="_compute_totals",
        currency_field="currency_id",
        help="Amount already paid on the invoice.",
    )
    installment_total = fields.Monetary(
        compute="_compute_totals",
        currency_field="currency_id",
    )
    difference = fields.Monetary(
        compute="_compute_totals",
        currency_field="currency_id",
    )

    @api.depends("line_ids.amount", "move_id")
    def _compute_totals(self):
        for wizard in self:
            if not wizard.move_id:
                wizard.invoice_total = 0.0
                wizard.paid_amount = 0.0
                wizard.installment_total = 0.0
                wizard.difference = 0.0
                continue
            wizard.invoice_total = wizard.move_id.amount_total
            wizard.paid_amount = wizard.move_id._get_installment_paid_amount()
            wizard.installment_total = sum(wizard.line_ids.mapped("amount"))
            wizard.difference = wizard.installment_total - wizard.invoice_total

    @api.model_create_multi
    def create(self, vals_list):
        wizards = super().create(vals_list)
        for wizard, vals in zip(wizards, vals_list, strict=False):
            if not vals.get("line_ids"):
                wizard._populate_lines()
        return wizards

    def _populate_lines(self):
        """Pre-fill the installments from the invoice.

        The amount already paid is isolated on its own installment, due at
        the current due date of the invoice: the past is frozen and the user
        only has to place the remaining amount.
        """
        self.ensure_one()
        move = self.move_id
        currency = move.currency_id
        commands = [Command.clear()]
        if move.installment_ids:
            commands += [
                Command.create(
                    {"date_maturity": line.date_maturity, "amount": line.amount}
                )
                for line in move.installment_ids
            ]
        else:
            due_date = (
                move.invoice_date_due
                or move.invoice_date
                or fields.Date.context_today(self)
            )
            paid = move._get_installment_paid_amount()
            remaining = currency.round(move.amount_total - paid)
            if currency.compare_amounts(paid, 0.0) > 0:
                commands.append(
                    Command.create({"date_maturity": due_date, "amount": paid})
                )
            if currency.compare_amounts(remaining, 0.0) > 0:
                commands.append(
                    Command.create({"date_maturity": due_date, "amount": remaining})
                )
        self.line_ids = commands

    def _validate(self):
        self.ensure_one()
        move = self.move_id
        if not self.env.user.has_group("account.group_account_invoice"):
            raise UserError(
                _("Only users able to manage invoices can define an installment plan.")
            )
        if not move.can_manage_installment_plan:
            raise UserError(
                _(
                    "The installment plan can only be defined on a posted "
                    "customer invoice that is not fully paid and has a single "
                    "receivable journal item."
                )
            )
        if not self.line_ids:
            # No installment left: the plan is removed
            return
        if any(not line.date_maturity for line in self.line_ids):
            raise UserError(_("All installments must have a due date."))
        if any(
            self.currency_id.compare_amounts(line.amount, 0.0) <= 0
            for line in self.line_ids
        ):
            raise UserError(
                _("The amount of an installment must be strictly positive.")
            )
        if self.currency_id.compare_amounts(self.difference, 0.0):
            raise UserError(
                _(
                    "The total amount of the installments must be equal to the "
                    "total amount of the invoice. Current difference: %(diff)s",
                    diff=self.currency_id.format(self.difference),
                )
            )
        dates = self.line_ids.sorted("id").mapped("date_maturity")
        if dates != sorted(dates):
            raise UserError(
                _("The due dates of the installments must be in ascending order.")
            )

    def action_apply(self):
        self.ensure_one()
        self._validate()
        move = self.move_id
        old_description = move._get_installment_plan_description() or _("none")
        if not self.line_ids:
            move._remove_installment_plan(old_description)
            return {"type": "ir.actions.act_window_close"}
        move.write(
            {
                "installment_ids": [Command.clear()]
                + [
                    Command.create(
                        {
                            "date_maturity": line.date_maturity,
                            "amount": line.amount,
                        }
                    )
                    for line in self.line_ids.sorted(
                        lambda line: (line.date_maturity, line.id)
                    )
                ]
            }
        )
        move._update_receivable_due_date()
        move.message_post(
            body=_(
                "Installment plan updated. Previous plan: %(old)s. "
                "New plan: %(new)s.",
                old=old_description,
                new=move._get_installment_plan_description(),
            )
        )
        return {"type": "ir.actions.act_window_close"}


class AccountInvoiceInstallmentPlanWizardLine(models.TransientModel):
    _name = "account.invoice.installment.plan.wizard.line"
    _description = "Invoice Installment Plan Wizard Line"
    _order = "date_maturity, id"

    wizard_id = fields.Many2one(
        comodel_name="account.invoice.installment.plan.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="wizard_id.currency_id",
        readonly=True,
    )
    date_maturity = fields.Date(string="Due Date", required=True)
    amount = fields.Monetary(
        required=True,
        currency_field="currency_id",
    )
