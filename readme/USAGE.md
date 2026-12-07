Everything lives under _CRM > Prospecting_, visible to sales users.

The module ships no products or profiles. Create each product you prospect for, with its
internal reference as a stable slug, and its prospecting profile in _CRM > Prospecting >
Profiles_. Sales managers edit the profiles; sales users can read them.

To brief the agent, open _CRM > Prospecting > Campaigns_, open a campaign, go to the
_Prospecting_ tab, pick a profile, an industry (the same list contacts use) and a
country, and fill in the target. With a country set, only that country's states can be
chosen. Campaigns can be searched by country and industry, and grouped by country.

The agent only works on campaigns whose stage is open for prospecting. _CRM >
Prospecting > Stages_ lists the campaign stages with their _Open for Prospecting_
option; stages start closed. Sales users can see the stages; changing them takes the
Administration > Settings access that Odoo requires for campaign stages. Leads
the agent creates are linked to the campaign and carry their fit score in the
_Prospecting_ tab of the lead; the agent's evidence goes in the lead's standard _Notes_
tab (the `description` field).

Before the email agent writes to a campaign's leads, fill in the campaign's _Email
Guidelines_ in its _Prospecting_ tab: the language to write in, the tone, the structure
and length, the call to action, what to avoid, example emails and any block to use word
for word. The agent emails no lead of a campaign without guidelines. Do not put an
opt-out line in the guidelines: it belongs in the sending user's signature, which every
email carries.

To send a campaign's emails through a specific outgoing mail server, an administrator
picks it in the campaign's _Outgoing Mail Server_ field (_Prospecting_ tab, visible only
with Administration > Settings access). Servers that belong to a user are not offered.
Messages sent to the customer from the lead's chatter (_Send message_) or its full
composer go through that server too, unless the composer names another one; internal
notes do not. Without one, Odoo picks the server as for any other email. When the
server only accepts some senders (its _FROM Filtering_), Odoo rewrites the sender as it
always does.

A reply sent from a campaign lead's chatter keeps the customer's email thread: without
a subject of its own, it takes the subject of the lead's latest email or message, with
"Re: " in front when it does not start with it already, and the full composer suggests
that subject. Internal notes do not count. A lead without a campaign, or without any
email yet, keeps its name as the subject, as in Odoo.

To collect every reply to a campaign's leads in one mailbox, an administrator fills in
the campaign's _Reply-To_ (same tab, same access) with one email address. Every email on
its leads then asks replies to go there: the agent's emails and anything anyone sends
from the lead, from its chatter or its full composer. Set up an incoming mail server in
Odoo that fetches that mailbox, without a default model: replies land on the lead they
answer, and other mail there is left out. Use a mailbox of its own, not the sending
mailbox, so Odoo never reads a mailbox that a warm-up tool also uses. Without a
Reply-To, Odoo picks it as for any other lead. Odoo stores only the bare address.
Duplicating a campaign keeps its Reply-To only when an administrator duplicates it.

The agent writes to a lead's email without creating a contact. The contact comes when
the customer answers: when a reply lands on a campaign lead that has no customer yet,
comes from the lead's own email address, and is not an automatic reply (an
`Auto-Submitted` header other than "no", as out-of-office answers carry), the lead gets
its customer and the reply is shown as written by them. That customer is the contact
that already has the lead's email; otherwise Odoo creates a contact from the lead
(contact name, email, phone, job position, address) under the company named as the
lead's _Company Name_. That company is reused when a company with the same name exists,
ignoring case and surrounding spaces, and created otherwise; a new company gets the
lead's address, website and notes and the campaign's industry, never the person's
email, phone or job position.
A lead without a contact name gets a contact named after its email address under that
company, so the lead keeps its own email. A reply from any other
address, an automatic reply, or a lead that already has a customer or no campaign
changes no contact.

Mark one pipeline stage as _Contacted (Prospecting)_ in _CRM > Configuration > Stages_
(for a sales team with its own stages, mark one of them). When the agent emails a lead,
the lead becomes an opportunity, gets its _Outreach Date_ (in its _Prospecting_ tab) and,
if it is in the first stage of its team, moves to that stage. The agent cannot email
anyone until a stage is marked.

### Follow-ups

Follow-ups are off by default. With them off, the agent emails one person per company and
the company is then blocked. To nudge people who do not reply, open the campaign's
_Prospecting_ tab and fill in the _Follow-ups_ section:

- _Follow-ups per Person_: how many nudges each emailed person gets, 1 to 3 (default 1).
  Odoo reads it when it sends, so changing it also changes sequences already running.
- _Follow-up 1_, _2_ and _3_: the text of each nudge, in plain text. `{first_name}` is
  replaced by the person's first name (the first word of the lead's contact name, or of
  its customer when that is a person). Without a first name, `{first_name}` and the
  spaces before it are removed: "Hola {first_name}," becomes "Hola,".
- _Follow-ups_: the switch. Odoo refuses to turn it on until the campaign has a
  _Reply-To_ (without it replies never reach the lead and everyone would be nudged) and
  a text for each nudge up to the count. Set up the Reply-To mailbox, and check that a
  test reply lands on the lead, before turning it on. Turning it off stops every pending
  nudge.

Only people first emailed after follow-ups were turned on get nudges: leads emailed
earlier keep the one-email rule. The campaign shows when they were turned on
(_Follow-ups Since_); turning them off and on again starts over from that moment.

Odoo sends the nudges itself, from the scheduled action _Prospecting: send follow-ups_,
every 30 minutes. No one approves them: write the texts with care. A person gets a nudge
4 business days (Monday to Friday, holidays not counted) after the date of the previous
email to them, between 09:00 and 12:00 Buenos Aires time. The nudge is posted on the
same lead, as a reply to the agent's first email (subject "Re: " and that email's
subject), from the same author and with the same signature. It adds one to the lead's
_Follow-ups Sent_ and updates its _Outreach Date_, without moving its stage. A nudge
waits while the previous email is not sent yet.

5 business days after the first person's last nudge, if nothing stopped the sequence,
the company is offered to the agent again with its other people. The agent writes to
the second person on its next run, with approval as usual, as a new email that does not
mention the first person, who is never offered again. The second person gets the same
nudges. After that the company is blocked for good: at most 2 people and 8 emails per
company. The second person is offered only when both campaigns, the first person's and
the one the agent works on, have follow-ups on.

A company's sequence ends for good, at once, when:

- anyone at the company answers, automatic replies (out-of-office) included. Every
  email that lands on a lead sets its _Last Reply_ (in its _Prospecting_ tab); an email
  received on any lead of the company, before this field existed too, counts;
- an email to the lead bounces, or its latest email failed to send, even for a passing
  server error;
- someone moves the lead out of the _Contacted_ stage, marks it won or lost, or changes
  its salesperson after the first email;
- the campaign's follow-ups are turned off.

A reply that does not land on the lead (a new email, or one forwarded by a colleague) is
not seen, and the nudges go on.

### Unanswered leads

Odoo marks lost, with the reason _No reply_, every campaign lead that gets no more
emails, from the scheduled action _Prospecting: mark unanswered leads lost_, once a day.
A lead is marked 5 business days after its last email when nobody at its company
answered, no one moved it out of the _Contacted_ stage, won or lost it, or changed its
salesperson, and it gets no more nudges: an email to it bounced or failed, its campaign
has follow-ups off, it was first emailed before they were turned on, or it got every
nudge. Its stage and salesperson stay as they are. Lost leads leave the pipeline; find
them with the _Lost_ filter, grouped by _Lost Reason_.

Being marked lost "No reply" does not end the company's sequence: the second person is
still offered as described above, and gets marked lost the same way when their own
emails end. A lead lost for any other reason, by anyone, still ends it.

When an email lands on a lead lost "No reply", automatic replies included, Odoo
restores it to its stage, without a lost reason. A lead lost for another reason stays
lost.

A lead someone marks lost by hand with the reason _No reply_ is treated the same way:
another person can still be emailed at its company, and a reply restores it.
