# Copyright 2026 Akretion France (http://www.akretion.com/)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestInstallmentPlan(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()
        cls.simple_accountman.email = "simple.accountman@example.com"
        cls.term_1 = cls.env["account.payment.term"].create(
            {
                "name": "1 installment",
                "line_ids": [
                    Command.create(
                        {"value": "percent", "value_amount": 100.0, "nb_days": 30}
                    )
                ],
            }
        )
        cls.term_2 = cls.env["account.payment.term"].create(
            {
                "name": "2 installments",
                "line_ids": [
                    Command.create(
                        {"value": "percent", "value_amount": 50.0, "nb_days": 30}
                    ),
                    Command.create(
                        {"value": "percent", "value_amount": 50.0, "nb_days": 60}
                    ),
                ],
            }
        )

    # --------------------------------------------------------------- helpers

    def _create_test_invoice(self, price_unit=1000.0, payment_term=None, post=True):
        return self._create_invoice_one_line(
            price_unit=price_unit,
            product_id=self.product_a,
            tax_ids=[Command.clear()],
            move_type="out_invoice",
            partner_id=self.partner_a,
            invoice_payment_term_id=payment_term or None,
            invoice_date=self.today,
            post=post,
        )

    def _create_invoice_without_payment_term(self, price_unit=1000.0):
        invoice = self._create_test_invoice(price_unit=price_unit, post=False)
        invoice.invoice_payment_term_id = False
        invoice.action_post()
        return invoice

    def _receivable_line(self, invoice):
        return invoice.line_ids.filtered(
            lambda line: line.account_id.account_type == "asset_receivable"
        )

    def _open_wizard(self, invoice):
        return self.env["account.invoice.installment.plan.wizard"].create(
            {"move_id": invoice.id}
        )

    def _set_lines(self, wizard, lines):
        """Set the wizard lines from a list of (days from today, amount)."""
        wizard.line_ids = [Command.clear()] + [
            Command.create(
                {
                    "date_maturity": self.today + timedelta(days=days),
                    "amount": amount,
                }
            )
            for days, amount in lines
        ]

    def _pay(self, invoice, amount):
        wizard = (
            self.env["account.payment.register"]
            .with_context(active_model="account.move", active_ids=invoice.ids)
            .create({"amount": amount, "payment_date": self.today})
        )
        wizard.action_create_payments()
        invoice.invalidate_recordset()

    # ------------------------------------------------------------------ tests

    def test_wizard_opened_from_the_button_is_prefilled(self):
        invoice = self._create_test_invoice(payment_term=self.term_1)
        wizard = self._open_wizard(invoice)
        self._set_lines(wizard, [(30, 500.0), (60, 500.0)])
        wizard.action_apply()
        invoice.invalidate_recordset()

        action = invoice.action_open_installment_plan_wizard()
        wizard = self.env[action["res_model"]].browse(action["res_id"])
        self.assertEqual(
            [(line.date_maturity, line.amount) for line in wizard.line_ids],
            [
                (self.today + timedelta(days=30), 500.0),
                (self.today + timedelta(days=60), 500.0),
            ],
        )

    def test_wizard_keeps_the_lines_given_at_creation(self):
        invoice = self._create_invoice_without_payment_term()
        wizard = self.env["account.invoice.installment.plan.wizard"].create(
            {
                "move_id": invoice.id,
                "line_ids": [
                    Command.create(
                        {
                            "date_maturity": self.today + timedelta(days=30),
                            "amount": 1000.0,
                        }
                    )
                ],
            }
        )
        self.assertEqual(len(wizard.line_ids), 1)
        self.assertEqual(wizard.line_ids.date_maturity, self.today + timedelta(days=30))

    def test_plan_sets_the_due_dates(self):
        """The invoice due date is the next unpaid installment."""
        invoice = self._create_invoice_without_payment_term()
        wizard = self._open_wizard(invoice)
        self.assertEqual(len(wizard.line_ids), 1)
        self.assertAlmostEqual(wizard.line_ids.amount, 1000.0, 2)

        self._set_lines(wizard, [(30, 300.0), (60, 300.0), (90, 400.0)])
        wizard.action_apply()
        invoice.invalidate_recordset()

        installments = invoice.installment_ids.sorted("date_maturity")
        self.assertEqual(len(installments), 3)
        self.assertEqual(invoice.invoice_date_due, self.today + timedelta(days=30))
        self.assertEqual(
            self._receivable_line(invoice).date_maturity,
            self.today + timedelta(days=90),
        )
        self.assertFalse(any(installments.mapped("paid")))
        self.assertAlmostEqual(invoice.installment_amount_due, 0.0, 2)

    def test_payment_allocation_and_amount_due(self):
        """A partially paid installment is not paid, the paid part is not
        claimed twice on the amount due."""
        invoice = self._create_invoice_without_payment_term(price_unit=34.0)
        wizard = self._open_wizard(invoice)
        self._set_lines(wizard, [(-30, 10.0), (-20, 20.0), (-10, 4.0)])
        wizard.action_apply()

        self._pay(invoice, 25.0)
        invoice.invalidate_recordset()
        installments = invoice.installment_ids.sorted("date_maturity")
        self.assertEqual(installments.mapped("paid"), [True, False, False])
        # 25 paid: 10 on the first installment, 15 on the second one.
        self.assertAlmostEqual(invoice.installment_amount_due, 9.0, 2)
        self.assertAlmostEqual(invoice.amount_residual, 9.0, 2)

    def test_invoice_date_due_follows_the_next_unpaid_installment(self):
        invoice = self._create_invoice_without_payment_term(price_unit=300.0)
        wizard = self._open_wizard(invoice)
        self._set_lines(wizard, [(0, 100.0), (30, 100.0), (60, 100.0)])
        wizard.action_apply()
        invoice.invalidate_recordset()
        self.assertEqual(invoice.invoice_date_due, self.today)

        self._pay(invoice, 100.0)
        invoice.invalidate_recordset()
        self.assertEqual(invoice.invoice_date_due, self.today + timedelta(days=30))
        # The first installment is paid and the next one is not due yet
        self.assertAlmostEqual(invoice.installment_amount_due, 0.0, 2)
        self.assertAlmostEqual(invoice.amount_residual, 200.0, 2)

    def test_prefill_of_a_partially_paid_invoice(self):
        """The paid part is isolated on a first installment."""
        invoice = self._create_invoice_without_payment_term()
        self._pay(invoice, 300.0)
        invoice.invalidate_recordset()

        wizard = self._open_wizard(invoice)
        self.assertAlmostEqual(wizard.paid_amount, 300.0, 2)
        self.assertEqual(
            [(line.date_maturity, round(line.amount, 2)) for line in wizard.line_ids],
            [(self.today, 300.0), (self.today, 700.0)],
        )
        self.assertAlmostEqual(wizard.difference, 0.0, 2)

        wizard.action_apply()
        invoice.invalidate_recordset()
        installments = invoice.installment_ids.sorted("date_maturity")
        self.assertEqual(len(installments), 2)
        self.assertEqual(installments.mapped("paid"), [True, False])
        self.assertEqual(invoice.invoice_date_due, self.today)

    def test_invalid_plans_are_refused(self):
        invoice = self._create_invoice_without_payment_term()
        wizard = self._open_wizard(invoice)
        self._set_lines(wizard, [(30, 500.0)])
        with self.assertRaisesRegex(UserError, "total amount of the installments"):
            wizard.action_apply()

        wizard = self._open_wizard(invoice)
        self._set_lines(wizard, [(60, 500.0), (30, 500.0)])
        with self.assertRaisesRegex(UserError, "ascending order"):
            wizard.action_apply()
        self.assertFalse(invoice.installment_ids)

    def test_refused_on_invoice_with_several_receivable_lines(self):
        invoice = self._create_test_invoice(payment_term=self.term_2)
        self.assertEqual(len(self._receivable_line(invoice)), 2)
        self.assertFalse(invoice.can_manage_installment_plan)

        wizard = self._open_wizard(invoice)
        with self.assertRaisesRegex(UserError, "single receivable journal item"):
            wizard.action_apply()

    def test_core_sync_keeps_the_last_installment_date(self):
        """Without payment term, the core synchronizes the receivable journal
        item on `needed_terms`: it must keep the last installment date."""
        invoice = self._create_invoice_without_payment_term()
        wizard = self._open_wizard(invoice)
        self._set_lines(wizard, [(30, 300.0), (60, 300.0), (90, 400.0)])
        wizard.action_apply()
        invoice.invalidate_recordset()

        invoice.write({"invoice_date_due": self.today + timedelta(days=15)})
        invoice.invalidate_recordset()
        self.assertEqual(
            self._receivable_line(invoice).date_maturity,
            self.today + timedelta(days=90),
        )
        self.assertEqual(len(self._receivable_line(invoice)), 1)

    def test_remove_the_plan_by_emptying_it(self):
        """Deleting all the installments in the wizard removes the plan."""
        invoice = self._create_invoice_without_payment_term()
        wizard = self._open_wizard(invoice)
        self._set_lines(wizard, [(30, 500.0), (60, 500.0)])
        wizard.action_apply()
        invoice.invalidate_recordset()

        wizard = self._open_wizard(invoice)
        self.assertEqual(len(wizard.line_ids), 2)
        wizard.line_ids = [Command.clear()]
        wizard.action_apply()
        invoice.invalidate_recordset()
        self.assertFalse(invoice.installment_ids)
        # Without payment term, the due date of the last installment is kept.
        self.assertEqual(invoice.invoice_date_due, self.today + timedelta(days=60))
        self.assertEqual(
            self._receivable_line(invoice).date_maturity, invoice.invoice_date_due
        )

    def test_remove_plan_with_payment_term(self):
        invoice = self._create_test_invoice(payment_term=self.term_1)
        wizard = self._open_wizard(invoice)
        self._set_lines(wizard, [(15, 500.0), (45, 500.0)])
        wizard.action_apply()
        invoice.invalidate_recordset()
        self.assertEqual(invoice.invoice_date_due, self.today + timedelta(days=15))

        wizard = self._open_wizard(invoice)
        wizard.line_ids = [Command.clear()]
        wizard.action_apply()
        invoice.invalidate_recordset()
        self.assertFalse(invoice.installment_ids)
        # The due date is computed back from the payment term.
        self.assertEqual(invoice.invoice_date_due, self.today + timedelta(days=30))
        self.assertEqual(
            self._receivable_line(invoice).date_maturity, invoice.invoice_date_due
        )

    def test_refused_on_paid_invoice(self):
        invoice = self._create_invoice_without_payment_term()
        wizard = self._open_wizard(invoice)
        self._set_lines(wizard, [(30, 500.0), (60, 500.0)])
        wizard.action_apply()
        self._pay(invoice, 1000.0)
        self.assertAlmostEqual(invoice.amount_residual, 0.0, 2)
        self.assertFalse(invoice.can_manage_installment_plan)

        wizard = self._open_wizard(invoice)
        with self.assertRaisesRegex(UserError, "not fully paid"):
            wizard.action_apply()
