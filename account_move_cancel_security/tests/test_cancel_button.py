# Copyright 2026 Akretion
# @author Benoît Guillot <benoit.guillot@akretion.com>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from lxml import etree

from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools.safe_eval import safe_eval


@tagged("post_install", "-at_install")
class TestInvoiceCancelButton(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user_invoice = new_test_user(
            cls.env,
            login="cancel_invoice",
            groups="base.group_user,account.group_account_invoice",
        )
        cls.user_cancel = new_test_user(
            cls.env,
            login="cancel_invoice_group",
            groups=(
                "base.group_user,account.group_account_invoice,"
                "account_move_cancel_security.group_cancel_invoice"
            ),
        )

    def _visible_cancel_buttons(self, user, move_type, state="draft"):
        arch = (
            self.env["account.move"].with_user(user).get_view(view_type="form")["arch"]
        )
        values = {"id": 1, "state": state, "move_type": move_type}
        return [
            button
            for button in etree.fromstring(arch).xpath(
                "//button[@name='button_cancel']"
            )
            if not safe_eval(button.get("invisible", "0"), values, values)
        ]

    def test_cancel_hidden_without_group(self):
        for move_type in ("out_invoice", "in_invoice", "out_refund", "in_refund"):
            self.assertFalse(
                self._visible_cancel_buttons(self.user_invoice, move_type),
                f"Cancel button should be hidden for {move_type}",
            )

    def test_cancel_visible_with_group(self):
        for move_type in ("out_invoice", "in_invoice", "out_refund", "in_refund"):
            self.assertEqual(
                len(self._visible_cancel_buttons(self.user_cancel, move_type)), 1
            )

    def test_other_move_types_unchanged(self):
        for move_type in ("entry", "out_receipt", "in_receipt"):
            self.assertEqual(
                len(self._visible_cancel_buttons(self.user_invoice, move_type)), 1
            )

    def test_accounting_manager_has_group(self):
        manager = new_test_user(
            self.env,
            login="cancel_invoice_manager",
            groups="account.group_account_manager",
        )
        self.assertTrue(
            manager.has_group("account_move_cancel_security.group_cancel_invoice")
        )
