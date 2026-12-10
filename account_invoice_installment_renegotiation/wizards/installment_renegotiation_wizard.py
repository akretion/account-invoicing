# Copyright 2026 - TODAY Akretion - Raphael Valyi <raphael.valyi@akretion.com>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from collections import defaultdict

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare
from odoo.tools.misc import format_amount, format_date


class InstallmentRenegotiationWizard(models.TransientModel):
    _name = "account.installment.renegotiation.wizard"
    _description = "Installment Renegotiation Wizard"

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

    original_total = fields.Monetary(
        compute="_compute_totals",
        currency_field="currency_id",
        help="Total amount of unreconciled installments before renegotiation",
    )

    new_total = fields.Monetary(
        compute="_compute_totals",
        currency_field="currency_id",
        help="Total amount of new installments",
    )

    difference = fields.Monetary(
        compute="_compute_totals",
        currency_field="currency_id",
        help="Difference between original and new totals (must be zero)",
    )

    line_ids = fields.One2many(
        comodel_name="account.installment.renegotiation.wizard.line",
        inverse_name="wizard_id",
        string="Installments",
    )

    payment_term_id = fields.Many2one(
        comodel_name="account.payment.term",
        string="New Payment Term",
        help="Select a payment term to automatically regenerate the installments.",
    )

    starting_date = fields.Date(
        required=True,
        help="Base date for computing the new payment term. "
        "Leave as the Invoice Date for corrections, "
        "or change to today's date for debt renegotiations.",
    )

    # -------------------------------------------------------------------------
    # HELPERS
    # -------------------------------------------------------------------------

    def _get_unreconciled_payment_term_lines(self):
        self.ensure_one()
        return self.move_id.line_ids.filtered(
            lambda line: line.display_type == "payment_term" and not line.reconciled
        )

    def _get_installment_lines_data(self, lines):
        return [
            {
                "date_maturity": line.date_maturity,
                "amount_currency": line.amount_currency,
            }
            for line in lines.sorted("date_maturity")
        ]

    def _match_original_lines(self):
        """Pair the wizard lines with the installments of the invoice.

        Return a dict {wizard line id: invoice line} when the wizard only moves
        the due dates, and None when the installments have to be re-created.
        """
        self.ensure_one()
        original_lines = self._get_unreconciled_payment_term_lines()
        if len(self.line_ids) != len(original_lines):
            return None
        lines_by_amount = defaultdict(list)
        for line in original_lines.sorted("date_maturity"):
            lines_by_amount[self.currency_id.round(abs(line.amount_currency))].append(
                line
            )
        matching = {}
        for wizard_line in self.line_ids.sorted("date_maturity"):
            candidates = lines_by_amount[self.currency_id.round(wizard_line.amount)]
            if not candidates:
                return None
            matching[wizard_line.id] = candidates.pop(0)
        return matching

    def _is_only_due_date_change(self):
        """Tell whether the installment amounts are all left unchanged.

        In that case the existing journal items are updated in place: this
        keeps their reconciliations, allows to change the due date of an
        installment that is already partially paid, and works on journals
        with a restricted hash mode (the due date is not part of the hash).
        """
        self.ensure_one()
        return self._match_original_lines() is not None

    def _payment_term_changed(self):
        """Tell whether another payment term has to be recorded on the invoice."""
        self.ensure_one()
        return bool(self.payment_term_id) and (
            self.move_id.invoice_payment_term_id != self.payment_term_id
        )

    def _has_changes(self, matching):
        """Tell whether the wizard actually changes anything."""
        self.ensure_one()
        if matching is None or self._payment_term_changed():
            return True
        return any(
            wizard_line.date_maturity != matching[wizard_line.id].date_maturity
            for wizard_line in self.line_ids
        )

    # -------------------------------------------------------------------------
    # ONCHANGE / CRUD
    # -------------------------------------------------------------------------

    @api.onchange("payment_term_id", "starting_date")
    def _onchange_payment_term_id(self):
        """Regenerate the installment lines when a new payment term/date is selected."""
        if (
            not self.payment_term_id
            or not self.starting_date
            or not self.original_total
        ):
            return

        currency = self.currency_id
        company = self.company_id

        # Calculate amount in company currency in case of multi-currency
        if currency != company.currency_id:
            amount_company = currency._convert(
                self.original_total, company.currency_id, company, self.starting_date
            )
        else:
            amount_company = self.original_total

        # Leverage standard Odoo 18 payment term computation
        # We pass the full remaining total as the 'untaxed' amount
        # to simply split the balance
        pay_term = self.payment_term_id._compute_terms(
            date_ref=self.starting_date,
            currency=currency,
            tax_amount_currency=0.0,
            tax_amount=0.0,
            untaxed_amount_currency=self.original_total,
            untaxed_amount=amount_company,
            company=company,
            cash_rounding=self.move_id.invoice_cash_rounding_id,
            sign=1,  # Wizard lines always display positive amounts
        )

        # Clear existing lines and create the new ones based on the term computation
        commands = [Command.clear()]
        commands += [
            Command.create(
                {
                    "date_maturity": fields.Date.to_date(line["date"]),
                    "amount": line["foreign_amount"],
                }
            )
            for line in pay_term.get("line_ids", [])
        ]

        self.line_ids = commands

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to auto-populate fields and installment lines."""
        for vals in vals_list:
            if "move_id" in vals:
                move = self.env["account.move"].browse(vals["move_id"])
                vals.setdefault("payment_term_id", move.invoice_payment_term_id.id)
                vals.setdefault(
                    "starting_date",
                    move.invoice_date or move.date or fields.Date.context_today(move),
                )

        wizards = super().create(vals_list)

        # Iterate to populate lines for each wizard created
        for wizard in wizards:
            wizard._populate_lines()

        return wizards

    def _populate_lines(self):
        """Populate wizard lines from the invoice's unreconciled payment_term lines."""
        self.ensure_one()
        commands = [Command.clear()]
        for line in self._get_unreconciled_payment_term_lines().sorted("date_maturity"):
            commands.append(
                Command.create(
                    {
                        "date_maturity": line.date_maturity,
                        "amount": abs(line.amount_currency),
                    }
                )
            )
        self.line_ids = commands

    @api.depends("line_ids.amount")
    def _compute_totals(self):
        for wizard in self:
            # Calculate original total from unreconciled payment_term lines
            payment_lines = wizard._get_unreconciled_payment_term_lines()
            wizard.original_total = sum(
                abs(line.amount_currency) for line in payment_lines
            )
            wizard.new_total = sum(wizard.line_ids.mapped("amount"))
            wizard.difference = wizard.new_total - wizard.original_total

    # -------------------------------------------------------------------------
    # VALIDATION
    # -------------------------------------------------------------------------

    def _validate_renegotiation(self):
        """Validate that the renegotiation is valid before applying it."""
        self.ensure_one()

        # Check user permission
        if not self.env.user.has_group("account.group_account_manager"):
            raise UserError(
                _(
                    "Only users with 'Billing Administrator' rights can "
                    "renegotiate installments."
                )
            )

        # Check move state
        if self.move_id.state != "posted":
            raise UserError(
                _("The invoice must be posted to renegotiate installments.")
            )

        # Check total hasn't changed
        precision = self.currency_id.rounding
        if float_compare(self.difference, 0, precision_rounding=precision) != 0:
            raise UserError(
                _(
                    "The total amount of installments must remain unchanged. "
                    "Current difference: %(diff)s",
                    diff=self.currency_id.format(self.difference),
                )
            )

        # Check at least one line
        if not self.line_ids:
            raise UserError(_("You must have at least one installment."))

        # Check all amounts are positive
        if any(line.amount <= 0 for line in self.line_ids):
            raise UserError(_("All installment amounts must be greater than zero."))

        # Check all dates are filled
        if any(not line.date_maturity for line in self.line_ids):
            raise UserError(_("All installments must have a due date."))

        if not self._is_only_due_date_change():
            self._check_installments_can_be_recreated()

    def _check_installments_can_be_recreated(self):
        """Check the installments can be removed and re-created."""
        self.ensure_one()
        # The due date is not protected by the lock dates, but the journal
        # items are re-created here, which is forbidden in a closed period.
        self.move_id._check_fiscal_lock_dates()
        self._check_hashed_entry()
        self._check_early_payment_discount()
        self._check_unreconciled_installments()

    def _check_early_payment_discount(self):
        """The early payment discount is stored on the installment itself."""
        self.ensure_one()
        payment_term = self.payment_term_id or self.move_id.invoice_payment_term_id
        if not payment_term.early_discount:
            return
        raise UserError(
            _(
                "The payment term %(term)s grants an early payment discount, "
                "which is stored on the installment itself: re-creating the "
                "installments would lose it.\n\n"
                "Record another payment term on the invoice, or only change "
                "the due dates.",
                term=payment_term.display_name,
            )
        )

    def _check_hashed_entry(self):
        """A hashed entry is legally not allowed to lose journal items."""
        self.ensure_one()
        move = self.move_id
        if move.inalterable_hash:
            raise UserError(
                _(
                    "The journal entry %(move)s is locked against inalterability "
                    "(hash chain): its journal items cannot be deleted, so the "
                    "installments cannot be re-created. Only their due dates can "
                    "be changed.",
                    move=move.display_name,
                )
            )

    def _check_unreconciled_installments(self):
        """The installments are re-created, which is forbidden once reconciled."""
        self.ensure_one()
        reconciled_lines = self._get_unreconciled_payment_term_lines().filtered(
            lambda line: line.matched_debit_ids or line.matched_credit_ids
        )
        if not reconciled_lines:
            return
        details = "\n".join(
            f"- {format_date(self.env, line.date_maturity)}: "
            f"{format_amount(self.env, abs(line.amount_currency), self.currency_id)}"
            for line in reconciled_lines.sorted("date_maturity")
        )
        raise UserError(
            _(
                "These installments are already (partially) reconciled:\n"
                "%(details)s\n\n"
                "Unreconcile them first: the installments are re-created as "
                "soon as their amount or their number changes.",
                details=details,
            )
        )

    # -------------------------------------------------------------------------
    # ACTIONS
    # -------------------------------------------------------------------------

    def action_apply(self):
        """Apply the renegotiation to the invoice."""
        self.ensure_one()
        matching = self._match_original_lines()
        self._validate_renegotiation()

        move = self.move_id
        original_lines = self._get_unreconciled_payment_term_lines()

        if not self._has_changes(matching):
            return {"type": "ir.actions.act_window_close"}

        old_lines_data = self._get_installment_lines_data(original_lines)

        ctx = dict(
            self.env.context,
            skip_invoice_sync=True,
            check_move_validity=False,
        )
        self._write_payment_term(ctx)

        if matching is None:
            self._recreate_installments(original_lines, ctx)
        else:
            self._update_due_dates(matching)

        self._update_invoice_due_date()

        # The installments no longer match the payment term, remember it.
        move.is_manually_modified = True

        # Post message to chatter
        move.message_post(
            body=move._get_installment_renegotiation_message(
                old_lines_data,
                self._get_installment_lines_data(
                    self._get_unreconciled_payment_term_lines()
                ),
            )
        )

        return {"type": "ir.actions.act_window_close"}

    def _update_due_dates(self, matching):
        """Move the due dates of the existing installments, in place."""
        for wizard_line in self.line_ids:
            matching[wizard_line.id].date_maturity = wizard_line.date_maturity

    def _update_invoice_due_date(self):
        """Keep the Due Date of the invoice in line with its installments.

        `invoice_date_due` is computed from the payment term, not from the
        installments, so it has to be set again once they are modified.

        The write is done with `skip_invoice_sync`: `invoice_date_due` is a
        dependency of `needed_terms`, and without a payment term it is even the
        key of the installments to synchronize. Writing it would make the core
        re-synchronize the installments from the payment term and destroy the
        ones that have just been renegotiated.
        """
        self.ensure_one()
        move = self.move_id
        due_dates = move.line_ids.filtered(
            lambda line: line.display_type == "payment_term"
        ).mapped("date_maturity")
        if due_dates and move.invoice_date_due != max(due_dates):
            move.with_context(skip_invoice_sync=True).invoice_date_due = max(due_dates)

    def _write_payment_term(self, ctx):
        """Record the new payment term on the invoice.

        `invoice_payment_term_id` is not writable on a posted move, while the
        installments are driven by the payment term selected in the wizard.
        """
        self.ensure_one()
        if not self._payment_term_changed():
            return
        self.move_id.with_context(**dict(ctx, skip_readonly_check=True)).write(
            {"invoice_payment_term_id": self.payment_term_id.id}
        )

    def _recreate_installments(self, original_lines, ctx):
        """Remove and re-create the installments, keeping the invoice total.

        The old and the new journal items never balance together, hence the
        balance check is disabled for these operations and verified at the end.
        """
        move = self.move_id

        sign = 1 if sum(original_lines.mapped("balance")) > 0 else -1
        amount_currency_total = sum(original_lines.mapped("amount_currency"))
        balance_total = sum(original_lines.mapped("balance"))
        # Keep the company currency rate used when the invoice was posted
        # instead of applying the rate of the current date.
        rate = balance_total / amount_currency_total if amount_currency_total else 1.0

        account = original_lines[0].account_id
        vals_list = []
        balances = []
        for wizard_line in self.line_ids.sorted("date_maturity"):
            amount_currency = sign * wizard_line.amount
            balance = move.company_currency_id.round(amount_currency * rate)
            balances.append(balance)
            vals_list.append(
                {
                    "move_id": move.id,
                    "display_type": "payment_term",
                    "account_id": account.id,
                    "date_maturity": wizard_line.date_maturity,
                    "amount_currency": amount_currency,
                    "currency_id": move.currency_id.id,
                    "partner_id": move.partner_id.id,
                }
            )
        # Absorb the rounding of the rate application on the last installment so
        # that the move remains balanced with the amount that has been posted.
        delta = balance_total - sum(balances)
        if not move.company_currency_id.is_zero(delta):
            balances[-1] += delta
        for vals, balance in zip(vals_list, balances, strict=False):
            vals["balance"] = balance

        self._hook_before_installments_unlink(original_lines)
        self.env["account.move.line"].with_context(**ctx).create(vals_list)
        # An invoice must not lose its journal items without these keys: they
        # disable the checks protecting the posted entries and the payment
        # terms. The hash chain protection is not affected.
        original_lines.with_context(
            **dict(ctx, dynamic_unlink=True, force_delete=True)
        ).unlink()
        self._hook_after_installments_recreate()

        if not move.company_currency_id.is_zero(sum(move.line_ids.mapped("balance"))):
            raise UserError(
                _(
                    "The renegotiation would unbalance the journal entry "
                    "%(move)s, it has been aborted.",
                    move=move.display_name,
                )
            )

    def _hook_before_installments_unlink(self, lines):
        """Hook called before the removal of the old installments.

        Modules linking records to the journal items of the installments (e.g.
        bank payment lines) can override it to update those records.
        """
        self.ensure_one()

    def _hook_after_installments_recreate(self):
        """Hook called once the new installments have been created.

        Modules linking records to the journal items of the installments (e.g.
        bank payment lines) can override it to recreate those records.
        """
        self.ensure_one()


class InstallmentRenegotiationWizardLine(models.TransientModel):
    _name = "account.installment.renegotiation.wizard.line"
    _description = "Installment Renegotiation Wizard Line"
    _order = "date_maturity"

    wizard_id = fields.Many2one(
        comodel_name="account.installment.renegotiation.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )

    date_maturity = fields.Date(
        string="Due Date",
        required=True,
    )

    amount = fields.Monetary(
        required=True,
        currency_field="currency_id",
    )

    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="wizard_id.currency_id",
        readonly=True,
    )

    company_id = fields.Many2one(related="wizard_id.company_id")
