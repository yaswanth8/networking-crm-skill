# Changelog

## 1.0.0 (2026-12-09)
- `/networking-crm` with a person, a pasted email thread or notes from a chat: logs who they are, what was said and when to follow up next.
- Follow-up rules: nudge after 7 days without a reply, at most 2 nudges then stop, a cadence per relationship (hiring manager 10 days, recruiter 14, referral 21, mentor 45, friend 90...), "going cold" when it's been twice that long.
- Drafts short, specific follow-ups, nudges, thank-you notes, referral asks and reconnects (`references/messages.md`). Never sends anything for you.
- `scripts/crm.py`: who-to-follow-up report, log a conversation, duplicate detection, `.ics` calendar export, and `--import-tracker` to bring in recruiter contacts from the us-job-search-automation tracker.
- Networking CRM dashboard artifact (follow-up queue, search and filters, per-person timeline, log touch, snooze, pause), or a paste-back list on plans without artifacts.
- Weekday reminders where Claude can schedule tasks; once-per-chat update check.
