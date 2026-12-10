# Copyright 2026 - TODAY Akretion - Raphael Valyi <raphael.valyi@akretion.com>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestInstallmentRenegotiation(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.invoice_date = fields.Date.today()
        cls.term_3 = cls.env["account.payment.term"].create(
            {
                "name": "3 installments",
                "line_ids": [
                    Command.create(
                        {"value": "percent", "value_amount": 33.33, "nb_days": 30}
                    ),
                    Command.create(
                        {"value": "percent", "value_amount": 33.33, "nb_days": 60}
                    ),
                    Command.create(
                        {"value": "percent", "value_amount": 33.34, "nb_days": 90}
                    ),
                ],
            }
        )
        # Used as message author, a partner without email needs the company one
        cls.simple_accountman.email = "simple.accountman@example.com"
        cls.term_epd = cls.env["account.payment.term"].create(
            {
                "name": "30 days, 2% early payment discount",
                "early_discount": True,
                "discount_percentage": 2.0,
                "discount_days": 10,
                "line_ids": [
                    Command.create(
                        {"value": "percent", "value_amount": 100.0, "nb_days": 30}
                    )
                ],
            }
        )

    def _create_test_invoice(
        self, move_type="out_invoice", payment_term=None, post=True, partner=None
    ):
        if payment_term is None:
            payment_term = self.term_3
        return self._create_invoice_one_line(
            price_unit=1000.0,
            product_id=self.product_a,
            tax_ids=[Command.clear()],
            move_type=move_type,
            partner_id=partner or self.partner_a,
            invoice_payment_term_id=payment_term or None,
            invoice_date=self.invoice_date,
            post=post,
        )

    def _create_invoice_without_payment_term(self, move_type="out_invoice"):
        """Create a posted invoice without payment term, whatever the defaults."""
        invoice = self._create_test_invoice(move_type=move_type, post=False)
        invoice.invoice_payment_term_id = False
        invoice.action_post()
        return invoice

    def _get_term_lines(self, invoice):
        return invoice.line_ids.filtered(
            lambda line: line.display_type == "payment_term"
        ).sorted("date_maturity")

    def _get_installments(self, invoice):
        return [
            (line.date_maturity, round(abs(line.amount_currency), 2))
            for line in self._get_term_lines(invoice)
        ]

    def _open_wizard(self, invoice):
        return (
            self.env["account.installment.renegotiation.wizard"]
            .with_user(self.simple_accountman)
            .create({"move_id": invoice.id})
        )

    def _register_partial_payment(self, invoice, amount):
        wizard = (
            self.env["account.payment.register"]
            .with_context(active_model="account.move", active_ids=invoice.ids)
            .create({"amount": amount, "payment_date": self.invoice_date})
        )
        wizard.action_create_payments()
        invoice.invalidate_recordset()

    def _split_total(self, invoice, number):
        """Split the invoice total in `number` installments, rounded."""
        total = invoice.amount_total
        amount = invoice.currency_id.round(total / number)
        return [amount] * (number - 1) + [
            invoice.currency_id.round(total - amount * (number - 1))
        ]

    def _replace_lines(self, wizard, invoice, number, days=30):
        commands = [Command.clear()]
        for index, amount in enumerate(self._split_total(invoice, number)):
            commands.append(
                Command.create(
                    {
                        "date_maturity": self.invoice_date
                        + timedelta(days=days * (index + 1)),
                        "amount": amount,
                    }
                )
            )
        wizard.line_ids = commands

    def test_due_dates_are_updated_in_place(self):
        """A due date change keeps the journal items, even when one is paid."""
        invoice = self._create_test_invoice()
        term_lines = self._get_term_lines(invoice)
        self.assertEqual(len(term_lines), 3)

        # A partial payment must not prevent the renegotiation: the journal
        # items are updated in place, not re-created.
        self._register_partial_payment(invoice, 100.0)
        self.assertTrue(
            self._get_term_lines(invoice).filtered(
                lambda line: line.matched_debit_ids or line.matched_credit_ids
            ),
            "the test needs a partially reconciled installment",
        )

        wizard = self._open_wizard(invoice)
        for wizard_line in wizard.line_ids:
            wizard_line.date_maturity += timedelta(days=30)
        wizard.action_apply()

        self.assertEqual(
            set(self._get_term_lines(invoice).ids),
            set(term_lines.ids),
            "the journal items should not be re-created",
        )
        self.assertEqual(
            self._get_installments(invoice),
            [
                (wizard_line.date_maturity, round(wizard_line.amount, 2))
                for wizard_line in wizard.line_ids
            ],
        )
        self.assertTrue(
            self._get_term_lines(invoice).filtered(
                lambda line: line.matched_debit_ids or line.matched_credit_ids
            ),
            "the reconciliation should be kept",
        )
        self.assertEqual(
            invoice.invoice_date_due,
            max(wizard_line.date_maturity for wizard_line in wizard.line_ids),
        )

    def test_due_date_updated_on_invoice_without_payment_term(self):
        """An invoice without payment term has a single installment."""
        invoice = self._create_invoice_without_payment_term()
        self.assertFalse(invoice.invoice_payment_term_id)
        term_lines = self._get_term_lines(invoice)
        self.assertEqual(len(term_lines), 1)

        wizard = self._open_wizard(invoice)
        wizard.line_ids.date_maturity = self.invoice_date + timedelta(days=45)
        wizard.action_apply()

        self.assertEqual(self._get_term_lines(invoice).ids, term_lines.ids)
        self.assertEqual(
            term_lines.date_maturity, self.invoice_date + timedelta(days=45)
        )

    def test_invoice_due_date_follows_the_installments(self):
        """The Due Date of the invoice is recomputed from the installments."""
        invoice = self._create_test_invoice(payment_term=self.pay_terms_a)
        self.assertEqual(invoice.invoice_date_due, self.invoice_date)

        wizard = self._open_wizard(invoice)
        self._replace_lines(wizard, invoice, 3)
        wizard.action_apply()

        invoice.invalidate_recordset()
        self.assertEqual(
            invoice.invoice_date_due, self.invoice_date + timedelta(days=90)
        )

    def test_payment_term_set_on_invoice_without_payment_term(self):
        """A payment term can be recorded without re-creating the installments."""
        term_30 = self.env["account.payment.term"].create(
            {
                "name": "30 days",
                "line_ids": [
                    Command.create(
                        {"value": "percent", "value_amount": 100.0, "nb_days": 30}
                    )
                ],
            }
        )
        invoice = self._create_invoice_without_payment_term()
        self.assertFalse(invoice.invoice_payment_term_id)
        term_lines = self._get_term_lines(invoice)

        wizard = self._open_wizard(invoice)
        wizard.payment_term_id = term_30
        wizard._onchange_payment_term_id()
        wizard.action_apply()

        self.assertEqual(invoice.invoice_payment_term_id, term_30)
        self.assertEqual(
            self._get_term_lines(invoice).ids,
            term_lines.ids,
            "a single installment must be updated in place",
        )
        self.assertEqual(
            term_lines.date_maturity, self.invoice_date + timedelta(days=30)
        )

    def test_installments_are_recreated(self):
        """One installment split in three, with the same total."""
        invoice = self._create_test_invoice(payment_term=self.pay_terms_a)
        self.assertEqual(len(self._get_term_lines(invoice)), 1)

        wizard = self._open_wizard(invoice)
        self._replace_lines(wizard, invoice, 3)
        wizard.action_apply()

        term_lines = self._get_term_lines(invoice)
        self.assertEqual(len(term_lines), 3)
        self.assertAlmostEqual(
            sum(line.amount_currency for line in term_lines), invoice.amount_total, 2
        )
        self.assertAlmostEqual(sum(invoice.line_ids.mapped("balance")), 0.0, 2)
        self.assertTrue(all(line.debit > 0 for line in term_lines))

    def test_early_payment_discount_is_kept(self):
        """The discount of the payment term is refused to be lost."""
        invoice = self._create_test_invoice(payment_term=self.term_epd)
        self.assertTrue(self._get_term_lines(invoice).discount_date)

        wizard = self._open_wizard(invoice)
        self._replace_lines(wizard, invoice, 3)
        with self.assertRaisesRegex(UserError, "early payment discount"):
            wizard.action_apply()

        # Only moving the due date is still possible, discount included.
        wizard = self._open_wizard(invoice)
        wizard.line_ids.date_maturity += timedelta(days=15)
        wizard.action_apply()

        term_lines = self._get_term_lines(invoice)
        self.assertEqual(len(term_lines), 1)
        self.assertTrue(term_lines.discount_date)

    def test_installments_are_recreated_without_payment_term(self):
        """A single installment of an invoice without payment term is split."""
        invoice = self._create_invoice_without_payment_term()
        self.assertFalse(invoice.invoice_payment_term_id)

        wizard = self._open_wizard(invoice)
        self._replace_lines(wizard, invoice, 3)
        wizard.action_apply()

        term_lines = self._get_term_lines(invoice)
        self.assertEqual(len(term_lines), 3)
        self.assertAlmostEqual(
            sum(line.amount_currency for line in term_lines), invoice.amount_total, 2
        )
        self.assertAlmostEqual(sum(invoice.line_ids.mapped("balance")), 0.0, 2)

    def test_due_date_realigned_on_invoice_without_payment_term(self):
        """The due date of an invoice without payment term follows the installments.

        Such an invoice carries a due date that is not necessarily its invoice
        date, and `invoice_date_due` is then the key the core uses to
        re-synchronize the installments: realigning it must not give the core
        the opportunity to re-synchronize them.
        """
        invoice = self._create_invoice_without_payment_term()
        new_due = invoice.invoice_date + timedelta(days=15)
        self._get_term_lines(invoice).date_maturity = new_due
        invoice.invoice_date_due = new_due
        invoice.invalidate_recordset()

        wizard = self._open_wizard(invoice)
        self._replace_lines(wizard, invoice, 3)
        wizard.action_apply()

        term_lines = self._get_term_lines(invoice)
        self.assertEqual(len(term_lines), 3)
        self.assertEqual(invoice.invoice_date_due, term_lines[-1].date_maturity)
        self.assertAlmostEqual(sum(invoice.line_ids.mapped("balance")), 0.0, 2)

    def test_installments_are_recreated_on_vendor_bill(self):
        """Payable installments are credits."""
        bill = self._create_test_invoice(
            move_type="in_invoice", payment_term=self.pay_terms_a
        )

        wizard = self._open_wizard(bill)
        self._replace_lines(wizard, bill, 2, days=15)
        wizard.action_apply()

        term_lines = self._get_term_lines(bill)
        self.assertEqual(len(term_lines), 2)
        self.assertTrue(all(line.credit > 0 for line in term_lines))
        self.assertAlmostEqual(sum(bill.line_ids.mapped("balance")), 0.0, 2)

    def test_no_change_does_nothing(self):
        """Applying an untouched wizard must not touch the journal items."""
        invoice = self._create_test_invoice(payment_term=self.pay_terms_a)
        term_lines = self._get_term_lines(invoice)
        message_count = len(invoice.message_ids)

        wizard = self._open_wizard(invoice)
        wizard.action_apply()

        self.assertEqual(self._get_term_lines(invoice).ids, term_lines.ids)
        self.assertEqual(len(invoice.message_ids), message_count)

    def test_total_must_remain_unchanged(self):
        invoice = self._create_test_invoice()
        wizard = self._open_wizard(invoice)
        for wizard_line in wizard.line_ids:
            wizard_line.amount += 100
        with self.assertRaises(UserError):
            wizard.action_apply()

    def test_partially_reconciled_installment_must_be_unreconciled(self):
        """Re-creating a partially reconciled installment is forbidden."""
        invoice = self._create_test_invoice()
        self._register_partial_payment(invoice, 100.0)
        self.assertTrue(
            self._get_term_lines(invoice).filtered(
                lambda line: line.matched_debit_ids or line.matched_credit_ids
            )
        )

        wizard = self._open_wizard(invoice)
        # Move an amount from one installment to another one: the total is
        # unchanged but the installments have to be re-created.
        wizard.line_ids[0].amount -= 10
        wizard.line_ids[1].amount += 10

        with self.assertRaisesRegex(UserError, "Unreconcile them first"):
            wizard.action_apply()

    def test_draft_invoice_cannot_be_renegotiated(self):
        invoice = self._create_test_invoice(post=False)
        self.assertFalse(invoice.can_renegotiate_installments)
        with self.assertRaises(UserError):
            invoice.with_user(self.simple_accountman).action_renegotiate_installments()

    def test_due_dates_can_move_in_a_closed_period(self):
        """The due date is not protected by the fiscal lock dates."""
        invoice = self._create_test_invoice()
        term_lines = self._get_term_lines(invoice)
        self.env.company.fiscalyear_lock_date = self.invoice_date + timedelta(days=1)

        wizard = self._open_wizard(invoice)
        for wizard_line in wizard.line_ids:
            wizard_line.date_maturity += timedelta(days=30)
        wizard.action_apply()

        self.assertEqual(set(self._get_term_lines(invoice).ids), set(term_lines.ids))
        self.assertEqual(
            self._get_installments(invoice),
            [
                (wizard_line.date_maturity, round(wizard_line.amount, 2))
                for wizard_line in wizard.line_ids
            ],
        )

    def test_installments_cannot_be_recreated_in_a_closed_period(self):
        """Re-creating the journal items of a closed period is refused."""
        invoice = self._create_test_invoice(payment_term=self.pay_terms_a)
        self.env.company.fiscalyear_lock_date = self.invoice_date + timedelta(days=1)

        wizard = self._open_wizard(invoice)
        self._replace_lines(wizard, invoice, 3)
        with self.assertRaises(UserError):
            wizard.action_apply()

    def test_journal_locked_against_inalterability(self):
        """The hash chain is protected, and only the due dates can move."""
        self.company_data["default_journal_sale"].restrict_mode_hash_table = True
        invoice = self._create_test_invoice()
        self.assertTrue(invoice.inalterable_hash)

        # The due date is not part of the hash: the installments can be moved
        # without breaking the integrity of the journal entry.
        hash_before = invoice._calculate_hashes("")[invoice]
        wizard = self._open_wizard(invoice)
        for wizard_line in wizard.line_ids:
            wizard_line.date_maturity += timedelta(days=15)
        wizard.action_apply()
        self.assertEqual(invoice._calculate_hashes("")[invoice], hash_before)

        # Re-creating the installments is refused, as the core forbids deleting
        # the journal items of a hashed entry.
        wizard = self._open_wizard(invoice)
        wizard.line_ids[1].amount += 10
        wizard.line_ids[0].amount -= 10
        with self.assertRaisesRegex(UserError, "inalterability"):
            wizard.action_apply()
