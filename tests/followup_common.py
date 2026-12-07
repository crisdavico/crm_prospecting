# Copyright 2026 Seedian
# License AGPL-3.0-or-later (https://www.gnu.org/licenses/agpl-3.0.html).

from contextlib import contextmanager

from freezegun import freeze_time

from odoo.tests import new_test_user

from odoo.addons.mail.tests.common import MailCase

REPLY_TO = "replies@outreach.example"

# An email answering the agent's first email, as the mail gateway receives it.
REPLY_TEMPLATE = """Return-Path: {return_path}
To: {to}
Received: by mx.acme.example
Message-ID: {msg_id}
Date: {date}
Subject: {subject}
From: {email_from}
{extra}MIME-Version: 1.0
Content-Type: text/plain; charset=utf-8
Content-Transfer-Encoding: 8bit

Thanks, let's talk.
"""

# Monday 2026-12-07 10:00 in Buenos Aires (UTC-3), as Odoo stores it (UTC).
MONDAY_10AM = "2026-12-07 13:00:00"


class FollowupCase(MailCase):
    """A campaign with follow-ups on, its leads, and the agent's first emails."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bot = new_test_user(
            cls.env,
            "followup_bot",
            name="Seedian Assistant",
            email="assistant@outreach.example",
            signature="Seedian Assistant, your sales helper",
            groups="sales_team.group_sale_salesman_all_leads",
        )
        cls.salesperson = new_test_user(
            cls.env,
            "followup_owner",
            name="Lead Owner",
            email="owner@outreach.example",
            notification_type="inbox",
            groups="sales_team.group_sale_salesman_all_leads",
        )
        cls.team = cls.env["crm.team"].create(
            {
                "name": "Outbound",
                "member_ids": [(4, cls.bot.id), (4, cls.salesperson.id)],
            }
        )
        cls.new_stage = cls.env["crm.stage"].create(
            {"name": "New", "sequence": -2, "team_ids": cls.team.ids}
        )
        cls.contacted = cls.env["crm.stage"].create(
            {
                "name": "Contacted",
                "sequence": -1,
                "team_ids": cls.team.ids,
                "prospecting_contacted": True,
            }
        )
        cls.qualified = cls.env["crm.stage"].create(
            {"name": "Qualified", "sequence": 100, "team_ids": cls.team.ids}
        )
        # Turned on before the emails the tests send.
        with freeze_time("2026-12-01 12:00:00"):
            cls.campaign = cls._create_campaign()

    @classmethod
    def _create_campaign(cls):
        return cls.env["utm.campaign"].create(
            {
                "title": "Outreach",
                "prospecting_email_guidelines": "Short and friendly.",
                "prospecting_reply_to": REPLY_TO,
                "prospecting_followup_template_1": "Hola {first_name}, ¿pudiste "
                "verlo?\nSaludos",
                "prospecting_followup_template_2": "Hola {first_name}, ¿seguimos?",
                "prospecting_followup_template_3": "Último mensaje, {first_name}.",
                "prospecting_followup_enabled": True,
            }
        )

    @classmethod
    def _lead(cls, name="Agustín Pérez", email="agustin.perez@acme.example", **values):
        return (
            cls.env["crm.lead"]
            .with_user(cls.bot)
            .create(
                {
                    "name": f"{name} - Acme",
                    "type": "lead",
                    "partner_name": "Acme",
                    "contact_name": name,
                    "email_from": email,
                    "team_id": cls.team.id,
                    "campaign_id": cls.campaign.id,
                    **values,
                }
            )
            .with_user(cls.env.user)
        )

    @contextmanager
    def _at(self, when):
        """Odoo's clock reads `when` (UTC, as stored)."""
        with freeze_time(when):
            yield

    def _first_email(self, lead, subject="Una idea para Acme", when=MONDAY_10AM):
        """The agent's first email to `lead`, sent at `when`."""
        with self._at(when), self.mock_mail_gateway():
            result = (
                self.env["crm.lead"]
                .with_user(self.bot)
                .prospecting_send_email(lead.id, subject, "Hola, una idea.")
            )
        return self.env["mail.message"].browse(result["message_id"])

    def _reply(self, lead, email_from=None, extra=""):
        """The gateway receives an answer to the latest email to `lead`."""
        last = lead.message_ids.filtered(lambda m: m.message_type == "comment")[:1]
        with self.mock_mail_gateway():
            self.format_and_process(
                REPLY_TEMPLATE,
                email_from or lead.email_from,
                REPLY_TO,
                subject=f"Re: {last.subject}",
                extra=f"In-Reply-To: {last.message_id}\n{extra}",
                target_model="crm.lead",
            )
