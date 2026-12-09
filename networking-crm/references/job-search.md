# Pairing with us-job-search-automation

The job-search skill finds postings and recruiter posts and saves them to a tracker dashboard. It never contacts recruiters. This skill picks up where it stops: who to write to, what to say, and when to follow up.

## What to import

From the tracker's `jobs` collection, take rows that have a contact (`contactName`, `contactEmail` or `contactUrl`):
- `status: Review` with `reviewReason: contact`: recruiter posts the user should answer (**Reach out** on the tracker).
- `status: Applied` rows that name a recruiter: worth a follow-up 5 to 7 days after applying.
- Skip rows with `skipReason: Spam / duplicate`; the script does this too.

Save them to `rows.json` (a list, or `{"rows": [...]}`) and run:

```
python3 scripts/crm.py contacts.json --import-tracker rows.json --write
```

It prints `{"added": [...ids], "updated": [...ids], "skipped": n}`. Matching is by email, LinkedIn profile, or name plus company, so re-running it is safe. New contacts are `status: new`, `relationship: recruiter`, tagged `job-search`, with the job in `jobs[]` and `howMet` set to the role. Existing contacts get the job appended. Phone numbers come over only because the recruiter published them on the post for applicants; don't add any from elsewhere.

On the dashboard path, write the resulting contacts to `contacts/<id>` in one batch.

## Following up on applications

For each `jobs[]` entry with status Applied and a recruiter, the follow-up after applying is the first nudge in `messages.md`. Mention the job title and, if there is one, the req number from the posting URL. When a contact has several jobs, mention only the most recent one unless the user asks.

When the user hears back, tell them they can also update the job tracker row (Interview, Offer, Rejected); this skill doesn't write to the tracker.

## Never

- Email, message, call or connect with a recruiter for the user.
- Send the contacts anywhere else (including Saryom's shared recruiter directory; that is the job-search skill's choice to make with the user).
