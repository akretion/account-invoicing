# Copyright 2026 Akretion
# @author Benoît Guillot <benoit.guillot@akretion.com>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import api, models


class AccountMove(models.Model):
    _inherit = "account.move"

    @api.depends(
        "restrict_mode_hash_table",
        "state",
        "inalterable_hash",
        "move_type",
    )
    def _compute_show_reset_to_draft_button(self):
        res = super()._compute_show_reset_to_draft_button()
        if not self.env.user.has_group(
            "account_move_reset_to_draft_security.group_reset_to_draft"
        ):
            for move in self:
                if move.is_invoice():
                    move.show_reset_to_draft_button = False
        return res
