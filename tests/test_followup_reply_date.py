# Copyright 2026 Seedian
# License AGPL-3.0-or-later (https://www.gnu.org/licenses/agpl-3.0.html).

from odoo.tests import tagged
from odoo.tools import mute_logger

from .followup_common import FollowupCase


@tagged("post_install", "-at_install")
class TestFollowupReplyDate(FollowupCase):
    """Every reply landing on a lead dates it (FU-2); nudge state starts empty."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.lead = cls._lead()

    def test_new_lead_has_no_reply_and_no_nudge(self):
        self.assertFalse(self.lead.prospecting_reply_date)
        self.assertEqual(self.lead.prospecting_followup_count, 0)

    @mute_logger("odoo.addons.mail.models.mail_thread")
    def test_reply_sets_the_date(self):
        self._first_email(self.lead)
        with self._at("2026-12-08 15:00:00"):
            self._reply(self.lead)
        self.assertEqual(
            str(self.lead.prospecting_reply_date), "2026-12-08 15:00:00"
        )

    @mute_logger("odoo.addons.mail.models.mail_thread")
    def test_automatic_reply_sets_the_date(self):
        self._first_email(self.lead)
        with self._at("2026-12-08 15:00:00"):
            self._reply(self.lead, extra="Auto-Submitted: auto-replied\n")
        self.assertEqual(
            str(self.lead.prospecting_reply_date), "2026-12-08 15:00:00"
        )
        # Still no customer from an automatic reply.
        self.assertFalse(self.lead.partner_id)

    @mute_logger("odoo.addons.mail.models.mail_thread")
    def test_reply_from_another_address_sets_the_date(self):
        self._first_email(self.lead)
        self._reply(self.lead, email_from="colleague@acme.example")
        self.assertTrue(self.lead.prospecting_reply_date)

    def test_outgoing_email_does_not_set_it(self):
        self._first_email(self.lead)
        self.assertFalse(self.lead.prospecting_reply_date)

    def test_copy_drops_reply_and_nudges(self):
        self.lead.sudo().write(
            {
                "prospecting_reply_date": "2026-12-08 15:00:00",
                "prospecting_followup_count": 2,
            }
        )
        copy = self.lead.copy()
        self.assertFalse(copy.prospecting_reply_date)
        self.assertEqual(copy.prospecting_followup_count, 0)
