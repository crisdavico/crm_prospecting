# Copyright 2026 Seedian
# License AGPL-3.0-or-later (https://www.gnu.org/licenses/agpl-3.0.html).

from unittest.mock import patch

from odoo.tests import tagged

from .followup_common import FollowupCase

# Times as Odoo stores them (UTC); Buenos Aires is UTC-3. The first email goes
# out on Monday 2026-12-07.
FRIDAY_9AM = "2026-12-11 12:00:00"
# The first email + 5 business days: Monday 2026-12-14.
NEXT_FRIDAY_EARLY = "2026-12-11 20:00:00"
NEXT_MONDAY = "2026-12-14 13:00:00"
# Friday's nudge + 5 business days: Friday 2026-12-18.
NEXT_THURSDAY = "2026-12-17 13:00:00"
NEXT_FRIDAY = "2026-12-18 13:00:00"


@tagged("post_install", "-at_install")
class TestLostNoReply(FollowupCase):
    """Leads that get no more emails are marked lost "No reply"; a reply restores
    them."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.person_1 = cls._lead()
        cls.person_2 = cls._lead("Rosa Díaz", "rosa.diaz@acme.example")
        cls.no_reply = cls.env.ref("crm_prospecting.lost_reason_no_reply")

    def setUp(self):
        super().setUp()
        self._first_email(self.person_1)

    def _nudge(self, when=FRIDAY_9AM):
        with self._at(when), self.mock_mail_gateway():
            self.env["crm.lead"]._cron_prospecting_send_followups()

    def _lose(self, when):
        with self._at(when):
            self.env["crm.lead"]._cron_prospecting_lose_unanswered()

    def assertLostNoReply(self, lead):
        self.assertFalse(lead.active)
        self.assertEqual(lead.won_status, "lost")
        self.assertEqual(lead.lost_reason_id, self.no_reply)
        self.assertEqual(lead.probability, 0)

    def assertOpen(self, lead):
        self.assertTrue(lead.active)
        self.assertFalse(lead.lost_reason_id)

    def test_scheduled_action(self):
        cron = self.env.ref("crm_prospecting.ir_cron_prospecting_lose_unanswered")
        self.assertTrue(cron.active)
        self.assertEqual((cron.interval_number, cron.interval_type), (1, "days"))
        self.assertEqual(cron.code, "model._cron_prospecting_lose_unanswered()")

    def test_lost_five_business_days_after_the_last_nudge(self):
        self._nudge()
        self.assertEqual(self.person_1.prospecting_followup_count, 1)
        self._lose(NEXT_THURSDAY)
        self.assertOpen(self.person_1)
        self._lose(NEXT_FRIDAY)
        self.assertLostNoReply(self.person_1)
        # Stage and salesperson stay as they were.
        self.assertEqual(self.person_1.stage_id, self.contacted)
        self.assertEqual(self.person_1.user_id, self.bot)

    def test_never_emailed_lead_untouched(self):
        self._nudge()
        self._lose(NEXT_FRIDAY)
        self.assertOpen(self.person_2)

    def test_not_lost_while_nudges_remain(self):
        """5 business days without the nudge sent: the nudge is still due."""
        self._lose(NEXT_FRIDAY)
        self.assertOpen(self.person_1)

    def test_reply_keeps_it_open(self):
        self._nudge()
        self._reply(self.person_1)
        self._lose(NEXT_FRIDAY)
        self.assertOpen(self.person_1)

    def test_reply_from_the_company_keeps_it_open(self):
        self._nudge()
        self.person_2.sudo().prospecting_reply_date = "2026-12-14 15:00:00"
        self._lose(NEXT_FRIDAY)
        self.assertOpen(self.person_1)

    def test_stage_moved_keeps_it_open(self):
        self._nudge()
        self.person_1.stage_id = self.qualified
        self._lose(NEXT_FRIDAY)
        self.assertOpen(self.person_1)

    def test_salesperson_changed_keeps_it_open(self):
        self._nudge()
        self.person_1.user_id = self.salesperson
        self.flush_tracking()
        self._lose(NEXT_FRIDAY)
        self.assertOpen(self.person_1)

    def test_won_untouched(self):
        self._nudge()
        self.person_1.action_set_won()
        self._lose(NEXT_FRIDAY)
        self.assertEqual(self.person_1.won_status, "won")
        self.assertTrue(self.person_1.active)

    def test_lost_by_a_person_untouched(self):
        other = self.env["crm.lost.reason"].create({"name": "Too expensive"})
        self._nudge()
        self.person_1.action_set_lost(lost_reason_id=other.id)
        self._lose(NEXT_FRIDAY)
        self.assertEqual(self.person_1.lost_reason_id, other)

    def test_bounced_lost_after_five_business_days(self):
        self.person_1.sudo().message_bounce = 1
        self._lose(NEXT_FRIDAY_EARLY)
        self.assertOpen(self.person_1)
        self._lose(NEXT_MONDAY)
        self.assertLostNoReply(self.person_1)

    def test_followups_off_lost_five_business_days_after_the_email(self):
        self.campaign.prospecting_followup_enabled = False
        self._lose(NEXT_FRIDAY_EARLY)
        self.assertOpen(self.person_1)
        self._lose(NEXT_MONDAY)
        self.assertLostNoReply(self.person_1)

    def test_followups_off_with_a_reply_keeps_it_open(self):
        self.campaign.prospecting_followup_enabled = False
        self._reply(self.person_1)
        self._lose(NEXT_MONDAY)
        self.assertOpen(self.person_1)

    def test_emailed_before_followups_were_on(self):
        """It never gets a nudge, so it is lost after its one email."""
        self.campaign.sudo().prospecting_followup_since = "2026-12-08 00:00:00"
        self._lose(NEXT_MONDAY)
        self.assertLostNoReply(self.person_1)

    def test_one_failing_lead_does_not_stop_the_others(self):
        self.campaign.prospecting_followup_enabled = False
        other = self._lead(
            "Juan Gómez", "juan.gomez@initech.example", partner_name="Initech"
        )
        self._first_email(other)
        original = type(self.env["crm.lead"])._prospecting_lose_unanswered

        def failing(lead):
            if lead == self.person_1:
                raise ValueError("boom")
            return original(lead)

        lead_class = type(self.env["crm.lead"])
        with patch.object(lead_class, "_prospecting_lose_unanswered", failing):
            self._lose(NEXT_MONDAY)
        self.assertOpen(self.person_1)
        self.assertLostNoReply(other)

    # The second person (F7) and the company block.

    def _offered(self, when):
        with self._at(when):
            result = (
                self.env["crm.lead"]
                .with_user(self.bot)
                .prospecting_outreach_candidates(self.campaign.id)
            )
        return [
            person["lead_id"]
            for company in result["companies"]
            for person in company["people"]
        ]

    def test_person_2_still_offered_after_person_1_is_lost(self):
        self._nudge()
        self._lose(NEXT_FRIDAY)
        self.assertLostNoReply(self.person_1)
        self.assertEqual(self._offered(NEXT_FRIDAY), [self.person_2.id])

    def test_bounced_person_1_lost_still_blocks_the_company(self):
        self._nudge()
        self.person_1.sudo().message_bounce = 1
        self._lose(NEXT_FRIDAY)
        self.assertLostNoReply(self.person_1)
        self.assertFalse(self._offered(NEXT_FRIDAY))

    def test_lost_person_1_gets_no_more_nudges(self):
        self._nudge()
        self._lose(NEXT_FRIDAY)
        self.campaign.prospecting_followups_per_person = 2
        self.assertFalse(self.person_1._prospecting_followup_due())
        self.assertEqual(self.person_1._prospecting_followup_stop_reason(), "no_reply")

    # A reply restores the lead.

    def test_reply_restores_the_lead(self):
        self._nudge()
        self._lose(NEXT_FRIDAY)
        self._reply(self.person_1)
        self.assertOpen(self.person_1)
        self.assertNotEqual(self.person_1.won_status, "lost")
        self.assertTrue(self.person_1.prospecting_reply_date)
        self.assertEqual(self.person_1.stage_id, self.contacted)
        self.assertIn("email", self.person_1.message_ids.mapped("message_type"))

    def test_automatic_reply_restores_the_lead(self):
        self._nudge()
        self._lose(NEXT_FRIDAY)
        self._reply(self.person_1, extra="Auto-Submitted: auto-replied\n")
        self.assertOpen(self.person_1)

    def test_reply_does_not_restore_a_lead_lost_by_a_person(self):
        other = self.env["crm.lost.reason"].create({"name": "Too expensive"})
        self.person_1.action_set_lost(lost_reason_id=other.id)
        self._reply(self.person_1)
        self.assertFalse(self.person_1.active)
        self.assertEqual(self.person_1.lost_reason_id, other)
