# Changelog

## 1.4.0 (2026-12-31)
- **Top 3**: `--top 3` turns the whole list into the few people most worth a message today, each with the reason and the draft that fits.
- **Merge duplicates**: `--merge KEEP OTHER` joins two records' logs, promises, jobs and tags.
- **Close one promise**: `--done ID --what "portfolio"` no longer closes everything you owe that person.
- **Fixed**: one impossible date (Feb 30) stopped every report; two people with the same name overwrote each other; "who do I know at Meta" also listed Metabase.
- Shorter instructions; 6 back-test cases in `tests/test_backtest.py`, 1 new eval.

## 1.3.0 (2026-12-24)
- **LinkedIn connections**: `crm.py --who-at Stripe --connections Connections.csv` searches your own LinkedIn export for people at a company. Nothing is stored unless you pick someone to add.
- **What gets replies**: `--stats` shows reply rate by channel and relationship and the usual days to a reply.
- Description shortened to fit the 1,024-character limit for uploads.
- New tests, 1 new eval; README version line corrected.

## 1.2.0 (2026-12-15)
- **Email follow-up drafter**: `crm.py --draft ID` writes a first draft from the contact's log and state. `--kind auto` picks intro (never contacted), first or second nudge (by unanswered count), thank-you (an interview in the last day), owe (deliver what the user promised), occasion, reconnect (going cold) or check-in, and says "stop" instead of a third nudge. It fills names, dates, role and the last thing said, leaves `[brackets]` for what only the user knows, and returns a `mailto:` link that opens the user's mail app with the draft. `--channel linkedin` drops subject and signature and warns past 300 characters.
- **Gifts and occasions**: contacts can carry `occasions` (birthday, work anniversary, wedding, new job...) with a yearly `MM-DD` date, gift flag, budget, ideas and past gifts. `crm.py --occasions` lists what's coming with the gift order-by date (`giftLeadDays`, default 7); the report gets an Occasions block and reminders, the calendar file gets yearly events, and the dashboard shows an occasion pill on the contact.
- New `references/occasions.md` (gift ideas and etiquette for recruiters, mentors and friends); the drafter is documented in `references/messages.md`. 2 new tests, 2 new evals.

## 1.1.0 (2026-12-10)
- **You owe**: `--log ... --owe "send portfolio" --owe-by DATE` tracks promises the user made; they lead the report until `--done ID`, pull the follow-up date forward, and show on the dashboard with a Done button.
- **Call prep brief**: `crm.py --brief ID` gives a one-screen brief: who, how you met, last touches, their promises, what you owe, jobs, relationship strength.
- **Who do I know at a company**: `crm.py --who-at COMPANY` ranks contacts at a company (works there, then job ties) by relationship strength for referral asks.
- SKILL.md tightened; 3 new tests, 2 new evals.

## 1.0.0 (2026-12-09)
- `/networking-crm` with a person, a pasted email thread or notes from a chat: logs who they are, what was said and when to follow up next.
- Follow-up rules: nudge after 7 days without a reply, at most 2 nudges then stop, a cadence per relationship (hiring manager 10 days, recruiter 14, referral 21, mentor 45, friend 90...), "going cold" when it's been twice that long.
- Drafts short, specific follow-ups, nudges, thank-you notes, referral asks and reconnects (`references/messages.md`). Never sends anything for you.
- `scripts/crm.py`: who-to-follow-up report, log a conversation, duplicate detection, `.ics` calendar export, and `--import-tracker` to bring in recruiter contacts from the us-job-search-automation tracker.
- Networking CRM dashboard artifact (follow-up queue, search and filters, per-person timeline, log touch, snooze, pause), or a paste-back list on plans without artifacts.
- Weekday reminders where Claude can schedule tasks; once-per-chat update check.
