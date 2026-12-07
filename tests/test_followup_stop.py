# Copyright 2026 Seedian
# License AGPL-3.0-or-later (https://www.gnu.org/licenses/agpl-3.0.html).

from odoo.tests import new_test_user, tagged

from .followup_common import FollowupCase


@tagged("post_install", "-at_install")
class TestFollowupStop(FollowupCase):
    """Why a lead's follow-up sequence ended, if it did (FU-4)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.lead = cls._lead()

    def setUp(self):
        super().setUp()
        self.first = self._first_email(self.lead)

    def _reason(self, lead=None):
        return (lead or self.lead)._prospecting_followup_stop_reason()

    def test_running(self):
        self.assertEqual(self.lead.stage_id, self.contacted)
        self.assertFalse(self._reason())

    def test_campaign_switch_off(self):
        self.campaign.prospecting_followup_enabled = False
        self.assertEqual(self._reason(), "followups_disabled")

    def test_no_campaign(self):
        self.lead.campaign_id = False
        self.assertEqual(self._reason(), "followups_disabled")

    def test_reply_on_the_lead(self):
        self.lead.sudo().prospecting_reply_date = "2026-12-08 15:00:00"
        self.assertEqual(self._reason(), "replied")

    def test_reply_from_anyone_at_the_company(self):
        colleague = self._lead("Rosa Díaz", "rosa.diaz@acme.example")
        colleague.sudo().prospecting_reply_date = "2026-12-08 15:00:00"
        self.assertEqual(self._reason(), "replied")

    def _inbound(self, lead):
        """An email that landed on `lead` before reply dates were recorded."""
        self.env["mail.message"].create(
            {
                "model": "crm.lead",
                "res_id": lead.id,
                "message_type": "email",
                "subtype_id": self.env.ref("mail.mt_comment").id,
                "email_from": lead.email_from,
                "body": "Gracias, no me interesa.",
            }
        )

    def test_reply_without_reply_date_still_stops(self):
        self._inbound(self.lead)
        self.assertFalse(self.lead.prospecting_reply_date)
        self.assertEqual(self._reason(), "replied")

    def test_reply_without_reply_date_at_the_company_stops(self):
        colleague = self._lead("Rosa Díaz", "rosa.diaz@acme.example")
        self._inbound(colleague)
        self.assertEqual(self._reason(), "replied")

    def test_reply_at_another_company_does_not_stop(self):
        other = self._lead(
            "Rosa Díaz", "rosa.diaz@initech.example", partner_name="Initech"
        )
        other.sudo().prospecting_reply_date = "2026-12-08 15:00:00"
        self.assertFalse(self._reason())

    def test_reply_on_a_lead_the_caller_cannot_read(self):
        """The company check reads past record rules, as the candidates do."""
        seller = new_test_user(
            self.env, "followup_seller", groups="sales_team.group_sale_salesman"
        )
        self.team.member_ids = [(4, seller.id)]
        lead = self._lead("Rosa Díaz", "rosa.diaz@acme.example", user_id=seller.id)
        self._first_email(lead)
        colleague = self._lead("Juan Gómez", "juan.gomez@acme.example")
        colleague.sudo().prospecting_reply_date = "2026-12-08 15:00:00"
        self.assertFalse(colleague.with_user(seller).has_access("read"))
        self.assertEqual(self._reason(lead.with_user(seller)), "replied")

    def test_bounce_counter(self):
        self.lead.sudo().message_bounce = 1
        self.assertEqual(self._reason(), "bounced")

    def test_latest_email_failed(self):
        self.first._prospecting_customer_notifications().sudo().notification_status = (
            "bounce"
        )
        self.assertEqual(self._reason(), "bounced")

    def test_stage_moved(self):
        self.lead.stage_id = self.qualified
        self.assertEqual(self._reason(), "stage_changed")

    def test_won(self):
        self.lead.action_set_won()
        self.assertEqual(self._reason(), "won")

    def test_lost(self):
        self.lead.action_set_lost()
        self.assertEqual(self._reason(), "lost")

    def _lose_no_reply(self):
        reason = self.env.ref("crm_prospecting.lost_reason_no_reply")
        self.lead.action_set_lost(lost_reason_id=reason.id)

    def test_lost_no_reply(self):
        self._lose_no_reply()
        self.assertEqual(self._reason(), "no_reply")

    def test_lost_no_reply_after_a_bounce(self):
        self.lead.sudo().message_bounce = 1
        self._lose_no_reply()
        self.assertEqual(self._reason(), "bounced")

    def test_lost_no_reply_after_a_company_reply(self):
        colleague = self._lead("Rosa Díaz", "rosa.diaz@acme.example")
        colleague.sudo().prospecting_reply_date = "2026-12-08 15:00:00"
        self._lose_no_reply()
        self.assertEqual(self._reason(), "replied")

    def test_salesperson_assigned_after_the_email(self):
        self.assertEqual(self.lead.user_id, self.bot)
        self.lead.user_id = self.salesperson
        self.flush_tracking()
        self.assertEqual(self._reason(), "salesperson_changed")

    def test_salesperson_set_before_the_email_does_not_stop(self):
        lead = self._lead(
            "Rosa Díaz", "rosa.diaz@initech.example", partner_name="Initech"
        )
        lead.user_id = self.salesperson
        self.flush_tracking()
        self._first_email(lead)
        self.assertFalse(self._reason(lead))
