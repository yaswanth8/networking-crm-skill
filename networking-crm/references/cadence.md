# Follow-up timing

The defaults below are what `scripts/crm.py` and the dashboard use when a contact has no `cadenceDays` and `meta/settings.cadence` doesn't override its relationship. They are starting points: a date someone actually named always wins.

| Relationship | Cadence (days) | Why |
|---|---|---|
| hiring-manager | 10 | Live processes move weekly; longer gaps read as lost interest. |
| recruiter | 14 | They work many reqs; every two weeks keeps the user on their list without being noise. |
| referral | 21 | Give them time to act, then check in when a matching role opens. |
| investor, client | 30 | Monthly touch, usually with an update. |
| peer, mentor | 45 | About every six weeks keeps a relationship warm. |
| colleague (former) | 60 | Every two months is enough for weak ties. |
| friend | 90 | Quarterly. |
| other | 30 | |

**Waiting on a reply** (`status: waiting`): nudge after `replyWaitDays` (default 7). The second nudge is due 7 days after the first; then stop. `maxNudges` (default 2) sets how many follow-ups are allowed after the first message, so the user never sends a fourth unanswered message. That limit is what keeps follow-ups from turning into pestering.

**After interviews**: thank-you the same day (within 24 hours). If they gave a decision date, follow up 2 business days after it; if not, 5 to 7 business days after the interview.

**Going cold**: an `active` contact whose last conversation is more than twice its cadence ago. The fix is a give-first reconnect (see `messages.md`), not a "long time no talk".

**Paused** contacts get no reminders. Use it for "not now" (a rejection, someone on leave), usually with a `nextFollowUp` 90 days out so they come back on their own when status returns to `active`.

**Time zones and days**: dates are calendar dates in the user's time zone. Don't schedule nudges for weekends: if a computed date falls on a Saturday or Sunday, saying "Monday" in the reply is fine; there's no need to change the stored date.
