# Occasions and gifts

Read this when the user mentions a contact's birthday, work anniversary, wedding, new baby, promotion, new job, retirement or a holiday they mark, or asks for gift ideas.

## Saving an occasion

Only dates the user gives, for people they want to remember. Never look up birthdays or personal events elsewhere.

```json
"occasions": [{"what": "birthday", "date": "03-14", "gift": true, "budget": 50,
               "ideas": ["coffee subscription", "book on product design"],
               "given": [{"year": 2025, "gift": "Blue Bottle gift card"}], "remindDays": 7}]
```

- `date`: `MM-DD` repeats yearly (birthdays, work anniversaries); `YYYY-MM-DD` is also yearly unless `"yearly": false` (a wedding or due date).
- `what`: birthday, work-anniversary, wedding, baby, promotion, new-job, retirement, holiday, or the user's own word.
- `gift`: true when the user wants to send something; `budget` in their currency.
- `given`: append what they gave once it's done, so next year's idea is different.
- `meta/settings.giftLeadDays` (default 7) is shipping time: the order-by date is that many days before.

`crm.py contacts.json --occasions [--days 30] --md` lists what's coming with order-by dates, budget, ideas and last gift. The main report adds an **Occasions** block, and reminders fire `remindDays` before (or when the order-by date arrives). The calendar file gets a yearly event per occasion.

## Gift ideas

Give 3 ideas that fit the relationship and the budget, each one line with a rough price:
- **Professional contacts** (recruiter, hiring manager, client): a message is usually enough. If a gift, keep it small and not personal: a book tied to something they said, a coffee or lunch gift card. Many companies cap what employees may accept (often around $25 to $100), and recruiters or hiring managers mid-process should get a thank-you note, not a gift.
- **Mentors and referrers**: a thoughtful book, a nice lunch, a donation in their name, or a handwritten note about the impact they had.
- **Colleagues and friends**: build from notes and the log (hobbies, places, things they mentioned). Never invent preferences.
- Don't repeat anything in `given`. If nothing in the log hints at taste, ask one question ("anything they're into?").

## The message

Every occasion gets a short note even without a gift: `crm.py contacts.json --draft <id> --kind occasion --md`. Birthday: one warm line plus an optional catch-up. Work anniversary or promotion: name something specific they did. New job: congrats, plus "let me know if I can help as you settle in". Use the channel they use with the user (from the log).
