# Copyright 2026 Akretion France (http://www.akretion.com/)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from datetime import timedelta

from odoo import Command, fields
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestInstallmentPlanReminder(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()

    def _create_test_invoice(self, price_unit=120.0):
        invoice = self._create_invoice_one_line(
            price_unit=price_unit,
            product_id=self.product_a,
            tax_ids=[Command.clear()],
            move_type="out_invoice",
            partner_id=self.partner_a,
            invoice_payment_term_id=None,
            invoice_date=self.today,
            post=False,
        )
        invoice.invoice_payment_term_id = False
        invoice.action_post()
        return invoice

    def _set_plan(self, invoice, lines):
        wizard = self.env["account.invoice.installment.plan.wizard"].create(
            {"move_id": invoice.id}
        )
        wizard.line_ids = [Command.clear()] + [
            Command.create(
                {
                    "date_maturity": self.today + timedelta(days=days),
                    "amount": amount,
                }
            )
            for days, amount in lines
        ]
        wizard.action_apply()
        invoice.invalidate_recordset()

    def _pay(self, invoice, amount):
        wizard = (
            self.env["account.payment.register"]
            .with_context(active_model="account.move", active_ids=invoice.ids)
            .create({"amount": amount, "payment_date": self.today})
        )
        wizard.action_create_payments()
        invoice.invalidate_recordset()

    def test_reminder_uses_the_installment_amount_due(self):
        invoice = self._create_test_invoice()
        self._set_plan(invoice, [(-20, 40.0), (-10, 40.0), (10, 40.0)])
        self._pay(invoice, 40.0)
        invoice.invalidate_recordset()
        # one installment due and unpaid, the last one is not due yet
        self.assertAlmostEqual(invoice.installment_amount_due, 40.0, 2)
        self.assertAlmostEqual(invoice.amount_residual, 80.0, 2)

        step = self.env["overdue.reminder.step"].create(
            {
                "partner_id": self.partner_a.id,
                "commercial_partner_id": self.partner_a.id,
                "user_id": self.env.user.id,
                "company_id": self.env.company.id,
                "invoice_ids": [Command.set(invoice.ids)],
            }
        )
        self.assertEqual(dict(step.total_residual()), {invoice.currency_id: 40.0})

    def test_reminder_selection_follows_the_plan(self):
        """The invoice leaves the reminders once the overdue installments are
        paid, even if the invoice itself is not fully paid."""
        invoice = self._create_test_invoice()
        self._set_plan(invoice, [(-20, 40.0), (-10, 40.0), (10, 40.0)])
        overdue_domain = [
            ("id", "=", invoice.id),
            ("invoice_date_due", "<", self.today),
        ]
        self.assertTrue(self.env["account.move"].search(overdue_domain))

        self._pay(invoice, 80.0)
        invoice.invalidate_recordset()
        self.assertEqual(invoice.invoice_date_due, self.today + timedelta(days=10))
        self.assertFalse(self.env["account.move"].search(overdue_domain))

    def test_templates_use_the_installment_field(self):
        template = self.env.ref(
            "account_invoice_overdue_reminder.overdue_invoice_reminder_mail_template"
        )
        for lang in self.env["res.lang"].search([]):
            body = template.with_context(lang=lang.code).body_html or ""
            self.assertIn("inv.installment_amount_due", body)
            self.assertNotIn("inv.amount_residual", body)

        view = self.env.ref(
            "account_invoice_overdue_reminder.report_overdue_reminder_document"
        )
        arch = view._get_combined_arch()
        self.assertTrue(arch.xpath("//span[@t-field='inv.installment_amount_due']"))
        self.assertFalse(arch.xpath("//span[@t-field='inv.amount_residual']"))
