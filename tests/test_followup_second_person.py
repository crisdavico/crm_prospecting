# Copyright 2026 Seedian
# License AGPL-3.0-or-later (https://www.gnu.org/licenses/agpl-3.0.html).

from odoo.tests import tagged

from .followup_common import FollowupCase

# Times as Odoo stores them (UTC); Buenos Aires is UTC-3.
FRIDAY_9AM = "2026-12-11 12:00:00"
# Friday's nudge + 5 business days: Monday 1 … Friday 5.
NEXT_THURSDAY = "2026-12-17 13:00:00"
NEXT_FRIDAY = "2026-12-18 13:00:00"


@tagged("post_install", "-at_install")
class TestFollowupSecondPerson(FollowupCase):
    """A company gets a second person once the first one's nudges end (FU-6)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.person_1 = cls._lead()
        cls.person_2 = cls._lead("Rosa Díaz", "rosa.diaz@acme.example")

    def setUp(self):
        super().setUp()
        self._first_email(self.person_1)

    def _nudge(self, when=FRIDAY_9AM):
        with self._at(when), self.mock_mail_gateway():
            self.env["crm.lead"]._cron_prospecting_send_followups()

    def _candidates(self, when):
        with self._at(when):
            return (
                self.env["crm.lead"]
                .with_user(self.bot)
                .prospecting_outreach_candidates(self.campaign.id)
            )

    def _offered(self, when):
        return [
            person["lead_id"]
            for company in self._candidates(when)["companies"]
            for person in company["people"]
        ]

    def test_blocked_while_person_1_is_nudged(self):
        result = self._candidates("2026-12-09 13:00:00")
        self.assertFalse(result["companies"])
        self.assertEqual(result["skipped_companies"], {"already_emailed": 1})

    def test_blocked_until_five_business_days_after_last_nudge(self):
        self._nudge()
        self.assertEqual(self.person_1.prospecting_followup_count, 1)
        self.assertFalse(self._offered(NEXT_THURSDAY))

    def test_person_2_offered_after_five_business_days(self):
        self._nudge()
        result = self._candidates(NEXT_FRIDAY)
        self.assertEqual(
            result["companies"],
            [
                {
                    "name": "Acme",
                    "people": [
                        {
                            "lead_id": self.person_2.id,
                            "name": "Rosa Díaz",
                            "job_title": False,
                            "fit_score": 0,
                            "shared_inbox": False,
                        }
                    ],
                }
            ],
        )
        # Person 1 is never offered again (D8).
        self.assertEqual(result["skipped_leads"]["already_emailed"], 1)

    def test_switch_off_keeps_todays_rule(self):
        self._nudge()
        self.campaign.prospecting_followup_enabled = False
        result = self._candidates(NEXT_FRIDAY)
        self.assertFalse(result["companies"])
        self.assertEqual(result["skipped_companies"], {"already_emailed": 1})

    def test_blocked_while_nudges_remain(self):
        self.campaign.prospecting_followups_per_person = 2
        self._nudge()
        self.assertFalse(self._offered(NEXT_FRIDAY))

    def test_lowered_count_makes_the_company_eligible_sooner(self):
        self.campaign.prospecting_followups_per_person = 2
        self._nudge()
        self.campaign.prospecting_followups_per_person = 1
        self.assertEqual(self._offered(NEXT_FRIDAY), self.person_2.ids)

    def test_blocked_when_the_sequence_ended(self):
        self._nudge()
        self.person_1.sudo().prospecting_reply_date = NEXT_THURSDAY
        result = self._candidates(NEXT_FRIDAY)
        self.assertFalse(result["companies"])
        self.assertEqual(result["skipped_companies"], {"already_emailed": 1})

    def test_blocked_when_person_1_moved_on(self):
        self._nudge()
        self.person_1.stage_id = self.qualified
        self.assertFalse(self._offered(NEXT_FRIDAY))

    def test_blocked_for_good_after_two_people(self):
        person_3 = self._lead("Juan Gómez", "juan.gomez@acme.example")
        self._nudge()
        self._first_email(self.person_2, when=NEXT_FRIDAY)
        self._nudge("2026-12-24 13:00:00")
        self.assertEqual(self.person_2.prospecting_followup_count, 1)
        # Long after person 2's last nudge, person 3 is still not offered.
        result = self._candidates("2027-01-15 13:00:00")
        self.assertNotIn(person_3.id, self._offered("2027-01-15 13:00:00"))
        self.assertEqual(result["skipped_companies"], {"already_emailed": 1})

    def test_person_2_gets_the_same_nudges(self):
        self._nudge()
        self._first_email(self.person_2, when=NEXT_FRIDAY)
        # Friday + 4 business days: Thursday.
        self._nudge("2026-12-24 13:00:00")
        self.assertEqual(self.person_2.prospecting_followup_count, 1)
        self.assertEqual(self.person_1.prospecting_followup_count, 1)
