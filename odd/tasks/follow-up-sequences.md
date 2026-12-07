# crm_prospecting — follow-up sequences (PLAN-follow-ups.md FU-1…FU-7)

Objective: Odoo nudges leads who did not reply and offers a second person per company
(F1–F10). Repo: `odoo/custom/src/crisdavico/crm_prospecting`, branch
`feat/follow-up-sequences` from `19.0` (f69e291). Delivery: ask-on-risk. Runner:
`invoke test -m crm_prospecting --mode update` from the seedian root (`-i` runs 0 tests
on the installed module). Source plan:
`/home/crisd/projects/seedian/agents/email-writer-agent/PLAN-follow-ups.md`.

## Specs

Decisions F1–F10 are quoted in the source plan and bind every spec below.

- **S1 (FU-1)** "On the campaign's Prospecting tab: a switch (proposal:
  `prospecting_followup_enabled`), a count (`prospecting_followups_per_person`, 1–3,
  default 1) and three templates (`prospecting_followup_template_1..3`). Constraints:
  count ≤ filled templates; switch on requires `prospecting_reply_to`." Check: "one test
  per constraint; the form shows the fields."
  - Assumption: the template check applies only while the switch is on (otherwise every
    existing campaign, count 1 and no template, would fail), and means templates 1..count
    are all filled, since nudge k uses template k.
- **S2 (FU-2)** "A field on the lead (proposal: `prospecting_reply_date`), set by the
  inbound handling in `crm_lead_reply.py` for every reply that lands on the lead,
  auto-replies included." Check: "a reply sets it; an `Auto-Submitted` reply sets it
  too; an outgoing message does not."
  - Verified: `_message_route_process` only sets a context key and calls super, so an
    auto-reply reaches `message_update`; only partner assignment skips it.
- **S3 (FU-3)** "A nudge counter on the lead (proposal: `prospecting_followup_count`). A
  nudge sets `prospecting_outreach_date` … and increments the counter. A nudge does not
  convert the lead or move its stage." Check: "after a nudge the counter is +1, the date
  is updated, stage unchanged."
- **S4 (FU-4)** "One method answering whether a lead's sequence has ended: any lead of
  the same company has a reply date; the last prospecting message bounced; the lead left
  the Contacted stage, was won or lost, or got a salesperson; "do not contact" is set;
  the campaign switch is off." Check: "one test per condition."
  - Verified: `convert_opportunity` assigns no salesperson without `user_ids`, but
    `crm.lead.user_id` defaults to the creating user and is tracked. So "got a
    salesperson" = a tracked `user_id` change after the lead's first email.
  - "Bounced" = the lead's bounce counter is above 0, or the latest email to its
    customer failed (bounce, exception, canceled).
  - "Do not contact" does not exist yet: no-op.
- **S5 (FU-5)** "A scheduled action that sends the due nudges. A lead is due when its
  campaign switch is on, its counter is below the campaign's count, 4 business days have
  passed since `prospecting_outreach_date`, the current Buenos Aires time is a weekday
  between 09:00 and 12:00, and FU-4 says the sequence has not ended. It posts on the lead
  through the same path as `prospecting_send_email`, threaded under the first email with
  subject `Re: <original subject>` and the step's template with `{first_name}` filled."
  Check: "tests for due / not due on each condition, the business-day count across a
  weekend, the time window, threading (parent / References) and the subject."
  - Assumption: business days count by Buenos Aires calendar date: a nudge is due from
    09:00 on the 4th business day after the date of the previous email.
  - Assumption: the latest email to the customer must have been sent (not pending).
  - Assumption: with no first name, `{first_name}` and the space before it are removed
    ("Hola {first_name}," → "Hola,"). First name = first word of the contact name, else
    of a person partner's name.
  - The nudge is authored by the author of the first email (the agent's user), so it
    carries the same signature.
  - Decision (user, 2026-12-07, L6): "Only after switch-on (Recommended)": only leads
    whose first email was sent after the switch was (last) turned on get nudges; older
    leads keep the one-email rule. The campaign stores when it was turned on.
- **S6 (FU-6)** "Change `_prospecting_company_block` and
  `prospecting_outreach_candidates`. With the switch off, today's rule holds. With it on:
  a company with one emailed person is a candidate again when that person's counter has
  reached the campaign's count, 5 business days have passed since their last nudge, and
  FU-4 says nothing stopped it; a company with two emailed people is blocked. The emailed
  person is never offered again (D8)." Check: "one test per case, including "switch off
  keeps today's rule", "person 1 is not offered" and "a lowered count makes the company
  eligible sooner"."
  - Assumption: the requesting campaign's switch must be on, and person 1's sequence is
    judged by person 1's own campaign (switch, count). Person 1, waiting in Contacted,
    does not count as an "opportunity in progress".
- **S7 (FU-7)** "Update `readme/` with the settings, the flow and the stop conditions;
  add es_AR translations; bump the module version." Check: "readme describes F1–F10;
  translations load."

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S1 | inline | done (RED→GREEN observed) | d97c169 |
| T2 | S2, S3 | inline | done (RED→GREEN); S3 nudge effects tested in T4 | d97c169, f529530 |
| T3 | S4 | inline | done (RED→GREEN); verifier B1 fixed with its probe | f529530, 2d3fae6 |
| T4 | S5 | inline | done (RED→GREEN); independent verifier run | f529530 |
| T5 | S6 | inline | done (RED→GREEN) | 021053b |
| T7 | S5 (L6) | inline | done (RED→GREEN observed; suite 222/222) | 713389d |
| T6 | S7 | inline | done (structural: suite 218/218, es_AR loaded, rst valid) | eb4a24e |

Route evidence: sequential units that build on each other (T3 needs T2, T4 needs T3, T5
needs T3); no parallelism reason, so inline.

## Log

- **L1 (2026-12-07, user):** "start building @PLAN-follow-ups.md"
- L2: Forecast ~900 authored lines across T1–T6 (over 400): ask-on-risk applies at
  publish time.
- L3: T1+T2 committed (d97c169); suite 170/170. RDD assess: medium, `under_budget`,
  boundary pending at 19.0. Engram mirror pending (no Engram tools in this session).
- L4: Independent verifier on f529530: S1-S4 PASS, S5 PARTIAL. B1: leads that replied
  before `prospecting_reply_date` existed could be nudged. Fixed in 2d3fae6 (any email
  received on a company lead also stops); probes added. B2 (open, needs the user): turning
  the switch on nudges every lead emailed earlier, however long ago. Notes kept: a
  transient SMTP failure ends the sequence ("bounced"); multi-company grouping follows the
  cron user's companies.
- L5: T5 committed 021053b, T6 eb4a24e; suite 218/218. FU-8 (PLAN.md § V2-B, D6/D10/D16
  amendments) edited in email-writer-agent, left uncommitted (that repo is on an
  unrelated branch). RDD: branch slice 19.0..eb4a24e assessed high (escalated item 1);
  review consent pending with the user.
- **L6 (2026-12-07, user):** on B2, chose "Only after switch-on (Recommended)": "Only
  leads emailed after the switch was turned on get nudges. Needs one more field on the
  campaign (the date it was turned on). Older leads keep today's one-email rule."
- L7: T7 committed; campaign gets `prospecting_followup_since`, set on each off→on.
- L8: Native review (lenses risk, resilience, reliability) of 19.0..49ab638: approved and
  acknowledged, 8 advisory findings, none blocking. Fixed R3-due-outside-guard (one lead
  failing its due check aborted the run) with a regression test; suite 223/223. Kept as
  later work: cron rescans ended/pre-switch leads (cost only); an internal or CC reply
  by email ends the company's sequence (safe direction); any stored inbound email,
  including alias-created leads, blocks follow-ups (safe direction); transient SMTP
  failure ends the sequence silently; cron commit path untested.
- L9 (2026-12-07, user): "push and open the PR". Single PR (delivery: single-pr) into
  `main`: https://github.com/crisdavico/crm_prospecting/pull/14, commits d97c169..e04090b.
