# Copyright 2026 Seedian
# License AGPL-3.0-or-later (https://www.gnu.org/licenses/agpl-3.0.html).

import logging
import re
from datetime import time, timedelta
from zoneinfo import ZoneInfo

from markupsafe import Markup

from odoo import api, fields, models

from .crm_lead_email import FAILED_EMAIL_STATUSES, REPLY_PREFIX

_logger = logging.getLogger(__name__)

FOLLOWUP_TIMEZONE = ZoneInfo("America/Argentina/Buenos_Aires")
"""Where business days and sending hours are counted."""

FOLLOWUP_BUSINESS_DAYS = 4
"""Business days from one email to a person to the next nudge."""

UNANSWERED_BUSINESS_DAYS = 5
"""Business days from the last email to a person who gets no more to marking them
lost "No reply"."""

FOLLOWUP_HOURS = (time(9), time(12))
"""Nudges go out from 09:00 to before 12:00, Buenos Aires time."""

FIRST_NAME = "{first_name}"
"""The only placeholder of a follow-up template."""


def local_now():
    """Odoo's current time in Buenos Aires."""
    return (
        fields.Datetime.now()
        .replace(tzinfo=ZoneInfo("UTC"))
        .astimezone(FOLLOWUP_TIMEZONE)
    )


def in_followup_window(moment):
    """Whether `moment` (Buenos Aires) is a weekday from 09:00 to before 12:00."""
    start, end = FOLLOWUP_HOURS
    return moment.weekday() < 5 and start <= moment.time() < end


def business_days_passed(since, days):
    """Whether `days` business days have passed since `since` (UTC, as stored).

    Counts Buenos Aires calendar dates, Monday to Friday, holidays ignored: an
    email on Monday at any hour reaches 4 business days on Friday.
    """
    day = since.replace(tzinfo=ZoneInfo("UTC")).astimezone(FOLLOWUP_TIMEZONE).date()
    while days:
        day += timedelta(days=1)
        if day.weekday() < 5:
            days -= 1
    return local_now().date() >= day


class CrmLead(models.Model):
    """Follow-ups: the nudges Odoo sends to a person who did not reply."""

    _inherit = "crm.lead"

    @api.model
    def _cron_prospecting_send_followups(self):
        """Send every due nudge, one lead at a time; nothing outside 09:00-12:00.

        A lead that fails is logged and left for the next run; the others go on.
        """
        if not in_followup_window(local_now()):
            return
        candidates = self.sudo().search(
            [
                ("campaign_id.prospecting_followup_enabled", "=", True),
                ("prospecting_outreach_date", "!=", False),
            ],
            order="prospecting_outreach_date, id",
        )
        # Outside a scheduled run, `_commit_progress` commits the caller's work.
        in_cron = bool(self.env.context.get("cron_id"))
        if in_cron:
            self.env["ir.cron"]._commit_progress(remaining=len(candidates))
        for lead in candidates:
            # The send checks whether the lead is due, inside the guard.
            try:
                with self.env.cr.savepoint():
                    lead._prospecting_send_followup()
            except Exception:
                # The savepoint rolled the database back, not the cache.
                self.env.invalidate_all()
                _logger.exception("Follow-up to lead %s failed", lead.id)
            if in_cron:
                self.env["ir.cron"]._commit_progress(1)

    @api.model
    def _cron_prospecting_lose_unanswered(self):
        """Mark lost "No reply" every lead that gets no more emails, one at a time.

        A lead that fails is logged and left for the next run; the others go on.
        """
        # A business day is at least a calendar day: this only narrows the search.
        cutoff = fields.Datetime.now() - timedelta(days=UNANSWERED_BUSINESS_DAYS)
        candidates = self.sudo().search(
            [
                ("campaign_id", "!=", False),
                ("prospecting_outreach_date", "!=", False),
                ("prospecting_outreach_date", "<=", cutoff),
            ],
            order="prospecting_outreach_date, id",
        )
        # Outside a scheduled run, `_commit_progress` commits the caller's work.
        in_cron = bool(self.env.context.get("cron_id"))
        if in_cron:
            self.env["ir.cron"]._commit_progress(remaining=len(candidates))
        for lead in candidates:
            try:
                with self.env.cr.savepoint():
                    lead._prospecting_lose_unanswered()
            except Exception:
                # The savepoint rolled the database back, not the cache.
                self.env.invalidate_all()
                _logger.exception("Marking lead %s lost failed", lead.id)
            if in_cron:
                self.env["ir.cron"]._commit_progress(1)

    def _prospecting_lose_unanswered(self):
        """Mark this lead lost "No reply" when it is due; whether it was marked.

        The lead's stage and salesperson stay as they are.
        """
        self.ensure_one()
        lead = self.sudo()
        # A reply landing at the same time waits, then retries and restores it.
        lead._prospecting_email_lock()
        if not lead._prospecting_unanswered_due():
            return False
        lead.action_set_lost(lost_reason_id=lead._prospecting_no_reply_reason().id)
        return True

    def _prospecting_unanswered_due(self):
        """Whether this lead gets no more emails and is marked lost "No reply" now.

        Due when it is open, the agent emailed it, 5 business days passed since its
        last email, nobody at its company answered, no person moved it, won it,
        lost it or changed its salesperson, and it gets no more nudges: an email to
        it bounced or failed, its campaign has follow-ups off, its first email went
        out before they were turned on, or it got every nudge its campaign sends.
        """
        self.ensure_one()
        lead = self.sudo()
        campaign = lead.campaign_id
        if not (
            lead.active
            and campaign
            and lead.prospecting_outreach_date
            and business_days_passed(
                lead.prospecting_outreach_date, UNANSWERED_BUSINESS_DAYS
            )
        ):
            return False
        reason = lead._prospecting_sequence_stop_reason()
        if reason:
            return reason == "bounced"
        if (
            not campaign.prospecting_followup_enabled
            or lead.prospecting_followup_count
            >= campaign.prospecting_followups_per_person
        ):
            return True
        emails = lead._prospecting_outreach_emails()
        return bool(
            not emails
            or not campaign.prospecting_followup_since
            or emails[0].date < campaign.prospecting_followup_since
        )

    def _prospecting_no_reply_reason(self):
        """The lost reason "No reply", or none when it was deleted."""
        return (
            self.env.ref(
                "crm_prospecting.lost_reason_no_reply", raise_if_not_found=False
            )
            or self.env["crm.lost.reason"]
        )

    def _prospecting_lost_no_reply(self):
        """Whether this lead is lost with the reason "No reply"."""
        self.ensure_one()
        reason = self._prospecting_no_reply_reason()
        return bool(reason) and not self.active and self.lost_reason_id == reason

    def _prospecting_followup_due(self):
        """Whether this lead gets its next nudge now.

        Due when its campaign has follow-ups on, its first email was sent after
        they were turned on, it got fewer nudges than the campaign's count, 4
        business days passed since its last email, which was sent, it is a weekday
        from 09:00 to 12:00 in Buenos Aires and its sequence has not ended.
        """
        self.ensure_one()
        lead = self.sudo()
        campaign = lead.campaign_id
        if not (
            campaign.prospecting_followup_enabled
            and lead.prospecting_outreach_date
            and lead.prospecting_followup_count
            < campaign.prospecting_followups_per_person
            and in_followup_window(local_now())
            and business_days_passed(
                lead.prospecting_outreach_date, FOLLOWUP_BUSINESS_DAYS
            )
        ):
            return False
        emails = lead._prospecting_outreach_emails()
        if (
            not emails
            or not campaign.prospecting_followup_since
            or emails[0].date < campaign.prospecting_followup_since
            or emails[-1]._prospecting_email_status() != "sent"
        ):
            return False
        return not lead._prospecting_followup_stop_reason()

    def _prospecting_send_followup(self):
        """Post this lead's next nudge under its first email; returns the message.

        The text is the campaign's template for the step, with the person's first
        name; the subject answers the first email's; the author is the first
        email's, so it carries the same signature. The lead gets one more nudge
        and its outreach date; nothing else changes.
        """
        self.ensure_one()
        lead = self.sudo()
        lead._prospecting_email_lock()
        if not lead._prospecting_followup_due():
            return self.env["mail.message"]
        step = lead.prospecting_followup_count + 1
        text = lead.campaign_id._prospecting_followup_template(step)
        first = lead._prospecting_outreach_emails()[:1]
        subject = first.subject or ""
        if not REPLY_PREFIX.match(subject):
            subject = f"Re: {subject}"
        html = Markup("<br>").join(lead._prospecting_fill_template(text).splitlines())
        recipient, _email = lead._prospecting_email_recipient()
        message = lead._prospecting_post_email(
            subject, html, first.author_id, recipient, parent=first
        )
        lead.write(
            {
                "prospecting_followup_count": step,
                "prospecting_outreach_date": fields.Datetime.now(),
            }
        )
        return message

    def _prospecting_fill_template(self, text):
        """`text` with the person's first name; without one, the placeholder and
        the spaces before it go ("Hola {first_name}," becomes "Hola,")."""
        self.ensure_one()
        person = self.contact_name
        if not person and self.partner_id and not self.partner_id.is_company:
            person = self.partner_id.name
        words = (person or "").split()
        if words:
            return text.replace(FIRST_NAME, words[0])
        return re.sub(r"[ \t]*" + re.escape(FIRST_NAME), "", text)

    def _prospecting_followup_stop_reason(self):
        """Why this lead's follow-up sequence ended, or False while it runs.

        It ends when the lead's campaign has follow-ups off, or for any reason of
        `_prospecting_sequence_stop_reason`.
        """
        self.ensure_one()
        lead = self.sudo().with_context(active_test=False)
        if not lead.campaign_id.prospecting_followup_enabled:
            return "followups_disabled"
        return lead._prospecting_sequence_stop_reason()

    def _prospecting_sequence_stop_reason(self):
        """Why this lead's sequence ended, whatever its campaign's switch, or False.

        It ends when the lead is won or lost, a person left it out of the Contacted
        stage or changed its salesperson after its first email, an email to it
        bounced or its latest email failed, or anyone at its company replied: a
        reply date, or any email received on one of its leads. The company is read
        past record rules. A lead lost "No reply" with none of those gives
        "no_reply": its own emails ended, its company may still get a second person.
        """
        self.ensure_one()
        lead = self.sudo().with_context(active_test=False)
        if lead.won_status == "won":
            return "won"
        no_reply = lead._prospecting_lost_no_reply()
        if not no_reply and (not lead.active or lead.won_status == "lost"):
            return "lost"
        if not lead.stage_id.prospecting_contacted:
            return "stage_changed"
        if lead._prospecting_salesperson_changed():
            return "salesperson_changed"
        emails = lead._prospecting_outreach_emails()
        if lead.message_bounce or (
            emails and emails[-1]._prospecting_email_status() in FAILED_EMAIL_STATUSES
        ):
            return "bounced"
        company = next(lead._prospecting_companies(), lead)
        if (
            any(company.mapped("prospecting_reply_date"))
            or company._prospecting_received()
        ):
            return "replied"
        return "no_reply" if no_reply else False

    def _prospecting_received(self):
        """Whether an email ever landed on any of these leads.

        Catches replies that came before reply dates were recorded.
        """
        return bool(
            self.ids
            and self.env["mail.message"]
            .sudo()
            .search_count(
                [
                    ("model", "=", self._name),
                    ("res_id", "in", self.ids),
                    ("message_type", "=", "email"),
                ],
                limit=1,
            )
        )

    def _prospecting_outreach_emails(self):
        """The emails to this lead's customer, oldest first, read past access rules.

        The first one is the agent's email that started the thread.
        """
        self.ensure_one()
        messages = (
            self.env["mail.message"]
            .sudo()
            .search(
                [
                    ("model", "=", self._name),
                    ("res_id", "=", self.id),
                    ("message_type", "=", "comment"),
                    ("subtype_id", "=", self.env.ref("mail.mt_comment").id),
                ],
                order="id",
            )
        )
        return messages.filtered(
            lambda message: message._prospecting_customer_notifications()
        )

    def _prospecting_salesperson_changed(self):
        """Whether a tracked salesperson change happened after the first email."""
        self.ensure_one()
        first = self._prospecting_outreach_emails()[:1]
        if not first:
            return False
        field = self.env["ir.model.fields"]._get(self._name, "user_id")
        return bool(
            self.env["mail.tracking.value"]
            .sudo()
            .search_count(
                [
                    ("field_id", "=", field.id),
                    ("mail_message_id.model", "=", self._name),
                    ("mail_message_id.res_id", "=", self.id),
                    ("mail_message_id", ">", first.id),
                ],
                limit=1,
            )
        )
