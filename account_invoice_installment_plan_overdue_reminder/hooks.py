# Copyright 2026 Akretion France (http://www.akretion.com/)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import logging

_logger = logging.getLogger(__name__)

# The templates are mail templates of other modules: they are duplicated in
# every active language, hence the replacement is done in the body of each
# language instead of being part of a data file.
TEMPLATE_XMLIDS = (
    "account_invoice_overdue_reminder.overdue_invoice_reminder_mail_template",
    "account_invoice_overdue_reminder_scheduler.overdue_reminder_alert_mail_template",
)
OLD_EXPR = "inv.amount_residual"
NEW_EXPR = "inv.installment_amount_due"


def post_init_hook(env):
    """Replace the amount due shown by the reminder templates by the amount
    due of the installment plan, when there is one.

    `installment_amount_due` falls back to the residual amount of the invoice
    when no installment plan is defined, so the template is valid for both
    cases.
    """
    for xmlid in TEMPLATE_XMLIDS:
        template = env.ref(xmlid, raise_if_not_found=False)
        if not template:
            continue
        translations = {}
        for lang in env["res.lang"].search([]):
            body = template.with_context(lang=lang.code).body_html or ""
            if OLD_EXPR in body:
                translations[lang.code] = body.replace(OLD_EXPR, NEW_EXPR)
        if translations:
            template.update_field_translations("body_html", translations)
            _logger.info(
                "Mail template %s updated for languages %s",
                xmlid,
                ", ".join(translations),
            )
