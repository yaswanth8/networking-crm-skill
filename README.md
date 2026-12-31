# Networking CRM: a Claude skill

Version 1.4.0 · [Changelog](CHANGELOG.md) · [Download](https://github.com/yaswanth8/networking-crm-skill/raw/main/dist/networking-crm.zip)

A private personal CRM that lives in your Claude chats. Tell Claude who you met, paste an email thread or your notes from a coffee chat, and it remembers what was said, works out when to follow up, and writes the follow-up for you to send. Built for job seekers and anyone keeping a professional network warm, and it pairs with the [us-job-search-automation](https://github.com/yaswanth8/job-search-skills) skill by importing the recruiters your job tracker found.

```
/networking-crm met Priya Shah, recruiter at Stripe, sent her my resume for Senior Data Engineer today
/networking-crm coffee with Marcus Lee (ex-teammate, now at Datadog), he'll refer me when a backend role opens, check back in 3 weeks
who should I follow up with?
write the thank-you note for today's Snowflake interview with Jen Wu
add the recruiters from my job tracker
Priya replied, onsite next Tuesday
```

## What you get

```
Nudge (no reply yet)
- Priya Shah (Stripe): no reply since Nov 27, nudge 1 of 2
Overdue follow-ups
- Marcus Lee (Datadog): was due Dec 1 (last: "offered to refer me once a backend role opens")
- Jen Wu (Snowflake): was due Dec 7 (last: "onsite scheduling next week")
Not contacted yet
- Sam Rivera (Insight Global)
Stop nudging (pause or archive?)
- Tom Baker (TekSystems): 3 messages without a reply

Want drafts for these?
```

- **Fifteen minutes?** The three people most worth a message today, why, and which draft to send.
- **Clean list.** Merges duplicate contacts and keeps both histories.
- **Search your LinkedIn connections.** Attach your own LinkedIn export and ask "who do I know at Stripe?". It is searched, not stored.
- **What gets replies.** Reply rate by channel and relationship, so you know where outreach is worth it.
- **Who to follow up with, today.** Waiting on a reply for a week? It's time for a nudge. A hiring manager said "next week" and next week passed? Overdue. Someone went quiet after three messages? It tells you to stop, so you never pester.
- **Drafts that sound like you.** Short, specific follow-ups, nudges, thank-you notes, referral asks and reconnect messages that mention the role, the req and what was last said, with one easy ask. You copy and send; Claude never sends anything.
- **One-click email drafts.** Ask for follow-ups and it picks the right message for each person (first nudge, second nudge, thank-you, the thing you promised, a reconnect), fills in the details from your history, and gives a link that opens it in your mail app, ready to send.
- **Birthdays, anniversaries and gifts.** Save the dates that matter; it reminds you a week ahead, tells you when to order a gift, suggests ideas within your budget, and remembers what you gave last time.
- **A rhythm for every relationship.** Hiring managers every 10 days, recruiters 14, referrals 21, mentors 45, friends 90. A date someone actually named always wins, and you can change any default.
- **Promises you made.** "I'll send my portfolio by Friday" is tracked under **You owe** until you tick it off, and the next follow-up moves up to match.
- **Call prep in one screen.** Before a call: who they are, how you met, the last few touches, what they promised, what you owe and the jobs in play.
- **Who do I know at Stripe?** Lists your contacts at a company, strongest relationship first, and drafts the referral ask.
- **Job-search pairing.** Recruiters saved by the job-search tracker come in with their jobs attached, without duplicates.
- **A private dashboard.** On plans with artifacts, everything lives on a **Networking CRM** dashboard: a follow-up queue, search and filters, a timeline per person, Log touch, Snooze and Pause, plus an "Ask Claude" button that copies a draft request.
- **Reminders on any plan.** A `.ics` calendar file with every follow-up date, or weekday morning checks where Claude can schedule tasks.

![Networking CRM dashboard](docs/dashboard.png)

Works on every Claude plan, Free included.

## Install

- **Claude.ai, any plan including Free**:
  1. Download [`dist/networking-crm.zip`](dist/networking-crm.zip).
  2. In Settings → Capabilities, turn on **Code execution and file creation** (called **Create and edit files** in newer layouts).
  3. Upload the zip in **Customize → Skills**.
- **Claude Code**: copy the `networking-crm/` folder into `~/.claude/skills/`.

## Inside

```
networking-crm/
├── SKILL.md                        the workflow: logging, drafting, keeping it, checking, job-search import
├── assets/networking-crm.html      the dashboard (an artifact with a small database)
├── scripts/crm.py                  who to follow up with, log a conversation, import tracker rows, calendar export
├── scripts/check_update.py         tells you when a newer version is on GitHub
├── VERSION                         the installed version
└── references/
    ├── messages.md                 follow-up, nudge, thank-you, referral, reconnect templates
    ├── cadence.md                  follow-up timing and why
    ├── job-search.md               pairing with the us-job-search-automation tracker
    └── scheduling.md               weekday reminders; loaded only when scheduling
```

The scripts use only the Python standard library and read only the files you give them.

## Privacy

Your contacts stay in your own chat or your own private dashboard. Claude stores only what you tell it (name, company, title, how you met, work email or profile link, what was said), never looks people up in data brokers, and never shares the list. It never sends an email or message, connects on LinkedIn or posts for you. The once-per-chat update check reads this repo's `networking-crm/VERSION` file (a few bytes) and sends nothing.

## Development

```
python3 -m unittest discover -s tests -v   # script tests
python3 tools/build.py                     # rebuild dist/ after any change
python3 tools/build.py --check             # CI: VERSION, SKILL.md and CHANGELOG agree, dist matches source
```

Release: bump `networking-crm/VERSION`, the `Version:` line in `SKILL.md` and this README, add a CHANGELOG entry, run `tools/build.py`, commit, and tag `vX.Y.Z`. `evals/evals.json` holds the test prompts used to check the skill against plain Claude.

MIT licensed.
