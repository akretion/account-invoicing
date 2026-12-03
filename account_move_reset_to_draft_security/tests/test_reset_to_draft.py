# Copyright 2026 Akretion
# @author Benoît Guillot <benoit.guillot@akretion.com>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestResetToDraftButton(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.partner = cls.env["res.partner"].create({"name": "Test partner"})
        cls.invoice = cls.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": cls.partner.id,
                "invoice_date": "2026-01-15",
                "invoice_line_ids": [
                    Command.create(
                        {"name": "Line", "quantity": 1.0, "price_unit": 100.0}
                    )
                ],
            }
        )
        cls.invoice.action_post()
        suspense_account = cls.env.company.account_journal_suspense_account_id
        cls.entry = cls.env["account.move"].create(
            {
                "move_type": "entry",
                "date": "2026-01-15",
                "line_ids": [
                    Command.create(
                        {
                            "account_id": suspense_account.id,
                            "debit": 10.0,
                        }
                    ),
                    Command.create(
                        {
                            "account_id": suspense_account.id,
                            "credit": 10.0,
                        }
                    ),
                ],
            }
        )
        cls.entry.action_post()
        cls.user_invoice = new_test_user(
            cls.env,
            login="reset_invoice",
            groups="base.group_user,account.group_account_invoice",
        )
        cls.user_reset = new_test_user(
            cls.env,
            login="reset_group",
            groups=(
                "base.group_user,account.group_account_invoice,"
                "account_move_reset_to_draft_security.group_reset_to_draft"
            ),
        )

    def test_reset_to_draft_hidden_without_group(self):
        self.assertFalse(
            self.invoice.with_user(self.user_invoice).show_reset_to_draft_button
        )

    def test_reset_to_draft_visible_with_group(self):
        self.assertTrue(
            self.invoice.with_user(self.user_reset).show_reset_to_draft_button
        )

    def test_journal_entry_not_restricted(self):
        self.assertTrue(
            self.entry.with_user(self.user_invoice).show_reset_to_draft_button
        )
