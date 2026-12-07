# Copyright 2026 Seedian
# License AGPL-3.0-or-later (https://www.gnu.org/licenses/agpl-3.0.html).

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.mail import email_normalize

MAX_FOLLOWUPS = 3
"""Most nudges one person may get."""


def text_lines(value):
    """The non-blank lines of `value`, stripped."""
    return [line.strip() for line in (value or "").splitlines() if line.strip()]


class UtmCampaign(models.Model):
    """The brief the prospecting agent reads before looking for leads."""

    _inherit = "utm.campaign"

    prospecting_profile_id = fields.Many2one(
        comodel_name="prospecting.profile",
        help="Product and ideal customer profile this campaign prospects for.",
    )
    prospecting_industry_id = fields.Many2one(
        comodel_name="res.partner.industry",
        help="Industry of the companies to look for, as set on contacts.",
    )
    prospecting_country_id = fields.Many2one(
        comodel_name="res.country",
        help="Country where the companies should be.",
    )
    prospecting_state_ids = fields.Many2many(
        comodel_name="res.country.state",
        relation="utm_campaign_prospecting_state_rel",
        column1="campaign_id",
        column2="state_id",
        string="Prospecting States",
        help="States or provinces where the companies should be.",
    )
    prospecting_city = fields.Char(
        help="City where the companies should be.",
    )
    prospecting_company_size = fields.Char(
        help="Size of the companies to look for, for example by employee count.",
    )
    prospecting_target_count = fields.Integer(
        help="How many leads the agent should find for this campaign.",
    )
    prospecting_goal = fields.Text(
        help="What this campaign aims to achieve. The agent reads it to focus its lead "
        "search.",
    )
    prospecting_email_guidelines = fields.Text(
        string="Email Guidelines",
        help="How the email agent writes to this campaign's leads: language, tone, "
        "structure, call to action, things to avoid, example emails and blocks to use "
        "word for word. Without guidelines the agent emails none of its leads.",
    )
    prospecting_mail_server_id = fields.Many2one(
        comodel_name="ir.mail_server",
        string="Outgoing Mail Server",
        domain=[("owner_user_id", "=", False)],
        help="Server the email agent sends this campaign's emails through. Empty: "
        "Odoo picks the server as for any other email.",
    )
    prospecting_reply_to = fields.Char(
        string="Reply-To",
        groups="base.group_system",
        # Copied by `copy_data` for admins only: others may not read it.
        copy=False,
        help="Address every email on this campaign's leads asks replies to go to, "
        "whoever sends it: the email agent or anyone writing from the lead. Odoo "
        "must fetch this mailbox so replies land on the lead. Empty: Odoo picks the "
        "Reply-To as for any other lead.",
    )
    prospecting_followup_enabled = fields.Boolean(
        string="Follow-ups",
        help="Odoo nudges each emailed person who does not reply, with the templates "
        "below, and emails a second person of the company once the first one's "
        "nudges end. Off: one email per company. Turning it off stops pending "
        "nudges. Needs a Reply-To, so replies reach the lead.",
    )
    prospecting_followup_since = fields.Datetime(
        string="Follow-ups Since",
        readonly=True,
        copy=False,
        help="When follow-ups were last turned on. Only leads first emailed after "
        "it get follow-ups.",
    )
    prospecting_followups_per_person = fields.Integer(
        string="Follow-ups per Person",
        default=1,
        help="How many nudges each emailed person gets, 1 to 3. Changing it also "
        "changes sequences already running.",
    )
    prospecting_followup_template_1 = fields.Text(
        string="Follow-up 1",
        help="Text of the first nudge. {first_name} is replaced by the person's first "
        "name.",
    )
    prospecting_followup_template_2 = fields.Text(
        string="Follow-up 2",
        help="Text of the second nudge. {first_name} is replaced by the person's first "
        "name.",
    )
    prospecting_followup_template_3 = fields.Text(
        string="Follow-up 3",
        help="Text of the third nudge. {first_name} is replaced by the person's first "
        "name.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._prospecting_clean_reply_to(vals)
            if vals.get("prospecting_followup_enabled"):
                vals["prospecting_followup_since"] = fields.Datetime.now()
        return super().create(vals_list)

    def write(self, vals):
        self._prospecting_clean_reply_to(vals)
        if vals.get("prospecting_followup_enabled"):
            # Turning follow-ups on dates them; saving them on again does not.
            turned_on = self.filtered(lambda c: not c.prospecting_followup_enabled)
            if turned_on:
                super(UtmCampaign, self - turned_on).write(vals)
                vals = {**vals, "prospecting_followup_since": fields.Datetime.now()}
                return super(UtmCampaign, turned_on).write(vals)
        return super().write(vals)

    def copy_data(self, default=None):
        vals_list = super().copy_data(default=default)
        if self.env.su or self.env.user.has_group("base.group_system"):
            for campaign, vals in zip(self, vals_list, strict=True):
                vals.setdefault("prospecting_reply_to", campaign.prospecting_reply_to)
        return vals_list

    @api.model
    def _prospecting_clean_reply_to(self, vals):
        """Store the Reply-To as its bare address; an invalid one fails the check."""
        value = vals.get("prospecting_reply_to")
        if value:
            vals["prospecting_reply_to"] = email_normalize(value, strict=True) or value

    @api.constrains("prospecting_reply_to")
    def _check_prospecting_reply_to(self):
        for campaign in self:
            value = campaign.prospecting_reply_to
            if value and not email_normalize(value, strict=True):
                raise ValidationError(
                    self.env._(
                        "The Reply-To of campaign %(name)s must be one email address.",
                        name=campaign.display_name,
                    )
                )

    @api.constrains("prospecting_followups_per_person")
    def _check_prospecting_followups_per_person(self):
        for campaign in self:
            count = campaign.prospecting_followups_per_person
            if not 1 <= count <= MAX_FOLLOWUPS:
                raise ValidationError(
                    self.env._(
                        "Campaign %(name)s must send between 1 and %(max)s follow-ups "
                        "per person.",
                        name=campaign.display_name,
                        max=MAX_FOLLOWUPS,
                    )
                )

    @api.constrains(
        "prospecting_followup_enabled",
        "prospecting_followups_per_person",
        "prospecting_followup_template_1",
        "prospecting_followup_template_2",
        "prospecting_followup_template_3",
        "prospecting_reply_to",
    )
    def _check_prospecting_followups(self):
        # The Reply-To is for administrators only; anyone may turn follow-ups on.
        for campaign in self.sudo().filtered("prospecting_followup_enabled"):
            if not campaign.prospecting_reply_to:
                raise ValidationError(
                    self.env._(
                        "Campaign %(name)s needs a Reply-To before follow-ups are "
                        "turned on: without it replies never reach the lead and "
                        "everyone would be nudged. Ask an administrator to set it.",
                        name=campaign.display_name,
                    )
                )
            if (
                campaign._prospecting_followup_template(
                    campaign.prospecting_followups_per_person
                )
                is False
            ):
                raise ValidationError(
                    self.env._(
                        "Campaign %(name)s sends %(count)s follow-ups per person: fill "
                        "in follow-up templates 1 to %(count)s.",
                        name=campaign.display_name,
                        count=campaign.prospecting_followups_per_person,
                    )
                )

    def _prospecting_followup_template(self, step):
        """The template of follow-up `step` (1 to 3), or False when one up to it is
        blank: nudge `step` needs every template before it too."""
        self.ensure_one()
        templates = [
            (self[f"prospecting_followup_template_{number}"] or "").strip()
            for number in range(1, MAX_FOLLOWUPS + 1)
        ]
        if not 1 <= step <= MAX_FOLLOWUPS or not all(templates[:step]):
            return False
        return templates[step - 1]

    @api.model
    def prospecting_outreach_brief(self, campaign_id):
        """What the email agent reads once before writing to campaign `campaign_id`.

        Refuses a campaign without email guidelines, since the agent writes to none
        of its leads. The ideal customer profile and buying signals are lists, one
        item per line of the profile.

        Returns ``{"campaign_id": id, "name": str, "goal": str | False,
        "email_guidelines": str, "profile": {"product": str, "description": str |
        False, "icp": [str], "buying_signals": [str]} | False}``.
        """
        campaign = self.browse(campaign_id).exists()
        if not campaign:
            raise UserError(
                self.env._("Campaign %(id)s does not exist.", id=campaign_id)
            )
        campaign.check_access("read")
        guidelines = (campaign.prospecting_email_guidelines or "").strip()
        if not guidelines:
            raise UserError(
                self.env._(
                    "Campaign %(name)s has no email guidelines: no email is written "
                    "for its leads. Fill them in on the campaign's Prospecting tab.",
                    name=campaign.display_name,
                )
            )
        profile = campaign.prospecting_profile_id
        return {
            "campaign_id": campaign.id,
            "name": campaign.title or campaign.display_name,
            "goal": campaign.prospecting_goal or False,
            "email_guidelines": guidelines,
            "profile": {
                "product": profile.product_id.display_name,
                "description": profile.description or False,
                "icp": text_lines(profile.icp),
                "buying_signals": text_lines(profile.buying_signals),
            }
            if profile
            else False,
        }

    @api.constrains("prospecting_country_id", "prospecting_state_ids")
    def _check_prospecting_states_country(self):
        for campaign in self:
            country = campaign.prospecting_country_id
            if not country:
                continue
            foreign = campaign.prospecting_state_ids.filtered(
                lambda state, country=country: state.country_id != country
            )
            if foreign:
                raise ValidationError(
                    self.env._(
                        "The prospecting states of campaign %(campaign)s must belong "
                        "to %(country)s. These do not: %(states)s.",
                        campaign=campaign.display_name,
                        country=country.name,
                        states=", ".join(foreign.mapped("name")),
                    )
                )
