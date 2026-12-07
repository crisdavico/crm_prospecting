# Copyright 2026 Seedian
# License AGPL-3.0-or-later (https://www.gnu.org/licenses/agpl-3.0.html).

from freezegun import freeze_time

from odoo.exceptions import ValidationError
from odoo.tests import Form, TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestFollowupSettings(TransactionCase):
    """A campaign's follow-up switch, count and templates (FU-1)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.campaign = cls.env["utm.campaign"].create(
            {
                "title": "Outreach",
                "prospecting_reply_to": "replies@outreach.example",
                "prospecting_followup_template_1": "Hola {first_name}, ¿lo viste?",
            }
        )

    def test_defaults(self):
        campaign = self.env["utm.campaign"].create({"title": "Fresh"})
        self.assertFalse(campaign.prospecting_followup_enabled)
        self.assertEqual(campaign.prospecting_followups_per_person, 1)

    def test_switch_off_needs_nothing(self):
        """Count 1 and no template is every existing campaign: it stays valid."""
        campaign = self.env["utm.campaign"].create({"title": "Fresh"})
        campaign.prospecting_followups_per_person = 3
        self.assertEqual(campaign.prospecting_followups_per_person, 3)

    def test_count_between_one_and_three(self):
        for count in (0, 4, -1):
            with self.subTest(count=count), self.assertRaises(ValidationError):
                self.campaign.prospecting_followups_per_person = count

    def test_switch_on(self):
        self.campaign.prospecting_followup_enabled = True
        self.assertTrue(self.campaign.prospecting_followup_enabled)

    def test_switch_on_records_when(self):
        self.assertFalse(self.campaign.prospecting_followup_since)
        with freeze_time("2026-12-07 13:00:00"):
            self.campaign.prospecting_followup_enabled = True
        self.assertEqual(
            str(self.campaign.prospecting_followup_since), "2026-12-07 13:00:00"
        )
        with freeze_time("2026-12-09 13:00:00"):
            self.campaign.write(
                {"prospecting_followup_enabled": True, "prospecting_goal": "More"}
            )
        self.assertEqual(
            str(self.campaign.prospecting_followup_since), "2026-12-07 13:00:00"
        )

    def test_created_on_records_when(self):
        with freeze_time("2026-12-07 13:00:00"):
            campaign = self.campaign.copy(
                {
                    "title": "Copy",
                    "prospecting_reply_to": "r@outreach.example",
                    "prospecting_followup_enabled": True,
                }
            )
        self.assertEqual(
            str(campaign.prospecting_followup_since), "2026-12-07 13:00:00"
        )

    def test_switch_on_needs_reply_to(self):
        self.campaign.prospecting_reply_to = False
        with self.assertRaisesRegex(ValidationError, "Reply-To"):
            self.campaign.prospecting_followup_enabled = True

    def test_reply_to_cannot_be_cleared_while_on(self):
        self.campaign.prospecting_followup_enabled = True
        with self.assertRaisesRegex(ValidationError, "Reply-To"):
            self.campaign.prospecting_reply_to = False

    def test_switch_on_needs_a_template_per_follow_up(self):
        self.campaign.prospecting_followups_per_person = 2
        with self.assertRaisesRegex(ValidationError, "template"):
            self.campaign.prospecting_followup_enabled = True
        self.campaign.prospecting_followup_template_2 = "¿Seguimos?"
        self.campaign.prospecting_followup_enabled = True
        self.assertTrue(self.campaign.prospecting_followup_enabled)

    def test_blank_template_does_not_count(self):
        self.campaign.prospecting_followup_template_1 = "   \n "
        with self.assertRaisesRegex(ValidationError, "template"):
            self.campaign.prospecting_followup_enabled = True

    def test_templates_fill_in_order(self):
        """Nudge 2 uses template 2: templates 1 and 3 do not make a count of 2."""
        self.campaign.write(
            {
                "prospecting_followup_template_3": "Último mensaje",
                "prospecting_followups_per_person": 2,
            }
        )
        with self.assertRaisesRegex(ValidationError, "template"):
            self.campaign.prospecting_followup_enabled = True

    def test_raising_the_count_while_on_needs_templates(self):
        self.campaign.prospecting_followup_enabled = True
        with self.assertRaisesRegex(ValidationError, "template"):
            self.campaign.prospecting_followups_per_person = 3

    def test_sales_user_can_turn_it_on(self):
        """The Reply-To is admin-only, but the check reads it for everyone."""
        user = new_test_user(
            self.env, "followup_seller", groups="sales_team.group_sale_salesman"
        )
        self.campaign.with_user(user).prospecting_followup_enabled = True
        self.assertTrue(self.campaign.prospecting_followup_enabled)

    def test_form_shows_the_fields(self):
        with Form(self.campaign) as form:
            form.prospecting_followups_per_person = 1
            form.prospecting_followup_template_2 = "¿Seguimos?"
            form.prospecting_followup_template_3 = "Último mensaje"
            form.prospecting_followup_enabled = True
        self.assertTrue(self.campaign.prospecting_followup_enabled)
