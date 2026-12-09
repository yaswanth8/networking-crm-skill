# Weekday reminders

One recurring job checks the whole list. Set it up once, after the list is saved, and reuse it. On plans without scheduled tasks, the calendar file (`scripts/crm.py --ics`) is the reminder instead.

## The job prompt

Whatever the scheduler, the scheduled prompt is the same, with the dashboard link filled in:

```
Run my networking check: use the networking-crm skill on my Networking CRM dashboard
(<dashboard URL>). Tell me who needs a nudge, who is overdue for a follow-up and who
I haven't contacted yet, top 5 at most, and include a ready-to-send draft for each.
This is an unattended run: do not send, post or draft anything in my email or
LinkedIn, and do not change any contact; only remind me.
```

The "unattended" line matters: nobody is there to approve a message, so the run only reminds and drafts in the reply.

## Pick a scheduler

Use the first one this session has. Look for the tools with ToolSearch before deciding one is missing.

| Environment | Tool | Notes |
|---|---|---|
| Claude Code on the web / cloud sessions | `create_trigger` (claude-code-remote) | A cron routine. Each run is a fresh session, so the prompt must carry the dashboard URL. |
| Claude Code CLI or desktop with scheduled tasks | `CronCreate`, or the app's scheduled tasks | Runs while the app or machine is on. |
| Claude.ai / Cowork with scheduled tasks | the scheduled-task tool or the Schedule button | Same prompt. |
| None of these | The calendar file | Offer `followups.ics`; otherwise suggest asking "who should I follow up with" on Mondays. |

## Frequency

Weekday mornings: `23 8 * * 1-5` (8:23 AM in the user's time zone; a minute other than :00 so runs don't all start at once). Follow-ups sent on weekends get fewer replies, so weekdays only. For a lighter touch, Mondays only (`23 8 * * 1`) with `--days 7`. Tell the user the schedule in their own time zone ("weekdays at 8:23 AM"). If the time zone is unknown and the scheduler needs one, use UTC and say so.

Before creating a job, list existing ones (`list_triggers`, `CronList`) and reuse any that already runs the networking check. When the list is empty, offer to delete the job.
