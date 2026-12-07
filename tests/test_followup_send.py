# Copyright 2026 Seedian
# License AGPL-3.0-or-later (https://www.gnu.org/licenses/agpl-3.0.html).

from unittest.mock import patch

from odoo import fields
from odoo.tests import tagged
from odoo.tools import mute_logger

from .followup_common import FollowupCase

# Times as Odoo stores them (UTC); Buenos Aires is UTC-3.
THURSDAY_10AM = "2026-12-10 13:00:00"
FRIDAY_8_59AM = "2026-12-11 11:59:00"
FRIDAY_9AM = "2026-12-11 12:00:00"
FRIDAY_11_59AM = "2026-12-11 14:59:00"
FRIDAY_NOON = "2026-12-11 15:00:00"
SATURDAY_10AM = "2026-12-12 13:00:00"


@tagged("post_install", "-at_install")
class TestFollowupSend(FollowupCase):
    """Odoo's scheduled action nudges people who did not reply (FU-3, FU-5)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.lead = cls._lead()
        cls.Lead = cls.env["crm.lead"]

    def setUp(self):
        super().setUp()
        self.first = self._first_email(self.lead)

    def _due(self, when, lead=None):
        with self._at(when):
            return (lead or self.lead)._prospecting_followup_due()

    def _run(self, when):
        """The scheduled action runs at `when`; returns the nudges it posted."""
        before = self.env["mail.message"].search([]).ids
        with self._at(when), self.mock_mail_gateway():
            self.Lead._cron_prospecting_send_followups()
        return self.env["mail.message"].search(
            [
                ("id", "not in", before),
                ("model", "=", "crm.lead"),
                ("message_type", "=", "comment"),
            ]
        )

    def _emails_to(self, address):
        return [mail for mail in self._mails if address in mail["email_to"][0]]

    # Timing

    def test_not_due_before_four_business_days(self):
        self.assertFalse(self._due(THURSDAY_10AM))

    def test_due_on_the_fourth_business_day(self):
        self.assertTrue(self._due(FRIDAY_9AM))
        self.assertTrue(self._due(FRIDAY_11_59AM))

    def test_only_between_9_and_12_buenos_aires(self):
        self.assertFalse(self._due(FRIDAY_8_59AM))
        self.assertFalse(self._due(FRIDAY_NOON))

    def test_not_on_weekends(self):
        self.assertFalse(self._due(SATURDAY_10AM))

    def test_business_days_skip_the_weekend(self):
        """Thursday's email: Friday, Monday, Tuesday, Wednesday."""
        lead = self._lead(
            "Rosa Díaz", "rosa.diaz@initech.example", partner_name="Initech"
        )
        self._first_email(lead, when=THURSDAY_10AM)
        self.assertFalse(self._due("2026-12-15 13:00:00", lead))  # Tuesday
        self.assertTrue(self._due("2026-12-16 12:00:00", lead))  # Wednesday 9:00

    def test_late_email_counts_by_date(self):
        """An email at 15:00 on Monday is nudged from 9:00 on Friday."""
        lead = self._lead(
            "Rosa Díaz", "rosa.diaz@initech.example", partner_name="Initech"
        )
        self._first_email(lead, when="2026-12-07 18:00:00")
        self.assertTrue(self._due(FRIDAY_9AM, lead))

    # Other conditions

    def test_not_due_when_switch_off(self):
        self.campaign.prospecting_followup_enabled = False
        self.assertFalse(self._due(FRIDAY_9AM))

    def test_not_due_when_sequence_ended(self):
        self.lead.sudo().prospecting_reply_date = THURSDAY_10AM
        self.assertFalse(self._due(FRIDAY_9AM))

    def test_not_due_without_an_email(self):
        lead = self._lead(
            "Rosa Díaz", "rosa.diaz@initech.example", partner_name="Initech"
        )
        self.assertFalse(self._due(FRIDAY_9AM, lead))

    def test_not_due_while_latest_email_is_pending(self):
        self.first._prospecting_customer_notifications().sudo().notification_status = (
            "ready"
        )
        self.assertFalse(self._due(FRIDAY_9AM))

    def test_not_due_when_emailed_before_switch_on(self):
        """Older leads keep the one-email rule."""
        lead = self._lead(
            "Rosa Díaz", "rosa.diaz@initech.example", partner_name="Initech"
        )
        self.campaign.prospecting_followup_enabled = False
        self._first_email(lead)
        with self._at("2026-12-08 13:00:00"):
            self.campaign.prospecting_followup_enabled = True
        self.assertFalse(self._due(FRIDAY_9AM, lead))
        self.assertFalse(self._run(FRIDAY_9AM).filtered(lambda m: m.res_id == lead.id))

    def test_turning_it_on_again_starts_over(self):
        self.campaign.prospecting_followup_enabled = False
        with self._at("2026-12-08 13:00:00"):
            self.campaign.prospecting_followup_enabled = True
        self.assertFalse(self._due(FRIDAY_9AM))

    def test_not_due_once_count_reached(self):
        self.lead.sudo().prospecting_followup_count = 1
        self.assertFalse(self._due(FRIDAY_9AM))

    # Sending

    def test_nudge(self):
        stage = self.lead.stage_id
        (nudge,) = self._run(FRIDAY_9AM)

        self.assertEqual(nudge.res_id, self.lead.id)
        self.assertEqual(nudge.parent_id, self.first)
        self.assertEqual(nudge.subject, "Re: Una idea para Acme")
        self.assertEqual(nudge.author_id, self.bot.partner_id)
        self.assertIn("Hola Agustín, ¿pudiste verlo?<br>Saludos", nudge.body)
        self.assertEqual(nudge._prospecting_email_status(), "sent")
        # FU-3: counter, date, stage.
        self.assertEqual(self.lead.prospecting_followup_count, 1)
        self.assertEqual(
            self.lead.prospecting_outreach_date, fields.Datetime.to_datetime(FRIDAY_9AM)
        )
        self.assertEqual(self.lead.stage_id, stage)
        self.assertEqual(self.lead.type, "opportunity")

    def test_nudge_email_threads_under_the_first(self):
        with self._at(FRIDAY_9AM), self.mock_mail_gateway():
            self.Lead._cron_prospecting_send_followups()
        (email,) = [
            mail
            for mail in self._mails
            if "agustin.perez@acme.example" in mail["email_to"][0]
        ]
        self.assertEqual(email["subject"], "Re: Una idea para Acme")
        self.assertIn(self.first.message_id, email["references"])
        self.assertIn("Seedian Assistant, your sales helper", email["body"])

    def test_no_customer_follower_gets_the_nudge(self):
        follower = self.env["res.partner"].create(
            {"name": "Watcher", "email": "watcher@acme.example"}
        )
        self.lead.message_subscribe(follower.ids)
        with self._at(FRIDAY_9AM), self.mock_mail_gateway():
            self.Lead._cron_prospecting_send_followups()
        self.assertFalse(
            [
                mail
                for mail in self._mails
                if "watcher@acme.example" in mail["email_to"][0]
            ]
        )

    def test_subject_already_a_reply(self):
        lead = self._lead(
            "Rosa Díaz", "rosa.diaz@initech.example", partner_name="Initech"
        )
        self._first_email(lead, subject="RE: Charla")
        nudges = self._run(FRIDAY_9AM)
        self.assertEqual(
            nudges.filtered(lambda m: m.res_id == lead.id).subject, "RE: Charla"
        )

    def test_no_first_name(self):
        lead = self._lead(
            "", "info@initech.example", partner_name="Initech", contact_name=False
        )
        self._first_email(lead)
        nudges = self._run(FRIDAY_9AM)
        body = nudges.filtered(lambda m: m.res_id == lead.id).body
        self.assertIn("Hola, ¿pudiste verlo?", body)
        self.assertNotIn("{first_name}", body)

    def test_first_name_from_a_person_partner(self):
        customer = self.env["res.partner"].create(
            {"name": "Rosa Díaz", "email": "rosa.diaz@initech.example"}
        )
        lead = self._lead(
            "",
            False,
            partner_name="Initech",
            contact_name=False,
            partner_id=customer.id,
        )
        self._first_email(lead)
        nudges = self._run(FRIDAY_9AM)
        self.assertIn(
            "Hola Rosa, ¿pudiste verlo?",
            nudges.filtered(lambda m: m.res_id == lead.id).body,
        )

    def test_second_nudge_uses_template_two(self):
        self.campaign.prospecting_followups_per_person = 2
        self._run(FRIDAY_9AM)
        # Friday's nudge: Monday 1 … Thursday 4.
        self.assertFalse(self._run("2026-12-16 13:00:00"))
        (nudge,) = self._run("2026-12-17 13:00:00")
        self.assertIn("Hola Agustín, ¿seguimos?", nudge.body)
        self.assertEqual(nudge.parent_id, self.first)
        self.assertEqual(nudge.subject, "Re: Una idea para Acme")
        self.assertEqual(self.lead.prospecting_followup_count, 2)
        # Count reached: no third one.
        self.assertFalse(self._run("2026-12-24 13:00:00"))

    def test_lowered_count_stops_running_sequences(self):
        self.campaign.prospecting_followups_per_person = 2
        self._run(FRIDAY_9AM)
        self.campaign.prospecting_followups_per_person = 1
        self.assertFalse(self._run("2026-12-17 13:00:00"))

    def test_action_sends_nothing_outside_the_window(self):
        self.assertFalse(self._run(FRIDAY_NOON))
        self.assertEqual(self.lead.prospecting_followup_count, 0)

    @mute_logger("odoo.addons.crm_prospecting.models.crm_lead_followup")
    def test_one_failing_lead_does_not_stop_the_others(self):
        other = self._lead(
            "Rosa Díaz", "rosa.diaz@initech.example", partner_name="Initech"
        )
        self._first_email(other)
        # The lead loses its email after the first one: posting fails.
        self.lead.sudo().email_from = False
        nudges = self._run(FRIDAY_9AM)
        self.assertEqual(nudges.mapped("res_id"), other.ids)
        self.assertEqual(self.lead.prospecting_followup_count, 0)

    @mute_logger("odoo.addons.crm_prospecting.models.crm_lead_followup")
    def test_one_lead_failing_its_check_does_not_stop_the_others(self):
        other = self._lead(
            "Rosa Díaz", "rosa.diaz@initech.example", partner_name="Initech"
        )
        self._first_email(other)
        Lead = type(self.env["crm.lead"])
        check = Lead._prospecting_followup_due

        def due(lead):
            if lead.id == self.lead.id:
                raise ValueError("broken lead")
            return check(lead)

        with patch.object(Lead, "_prospecting_followup_due", autospec=True) as mock:
            mock.side_effect = due
            nudges = self._run(FRIDAY_9AM)
        self.assertEqual(nudges.mapped("res_id"), other.ids)

    def test_scheduled_action_exists(self):
        cron = self.env.ref("crm_prospecting.ir_cron_prospecting_send_followups")
        self.assertTrue(cron.active)
        self.assertEqual(cron.model_id.model, "crm.lead")
