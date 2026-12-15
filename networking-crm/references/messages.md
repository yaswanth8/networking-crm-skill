# Writing follow-ups

Every message is something the user sends under their own name, so it should sound like them on a good day: short, specific, warm, with one easy ask. These are shapes, not scripts. Fill the brackets from the contact's log; drop any line that has nothing real behind it.

## Rules that matter most

1. **Lead with the context they need to place the user.** Recruiters juggle dozens of candidates: "We spoke on Nov 27 about the Senior Data Engineer role (req 4471)" beats "Hope you're doing well".
2. **One ask, easy to answer.** A yes/no or a date. Not "let me know your thoughts".
3. **Short.** Email 50 to 120 words. LinkedIn connection note under 300 characters (LinkedIn's limit is 300 for a note). Text 2 to 4 lines.
4. **No guilt, no pressure.** Never "following up again since I haven't heard back", "per my last email", or fake urgency. A nudge assumes they were busy.
5. **Give before you ask** when it has been a while: congrats on a launch or new role, something useful, a short update on the user.
6. **Subject lines** (email): reuse the thread's subject (reply in thread) for nudges. New thread: role + name, e.g. "Senior Data Engineer: Yaswanth K".
7. **No invented facts.** Don't claim a mutual friend, an article, or a skill that isn't in the log or the user's profile.

## The drafter

`crm.py contacts.json --draft <id> --md` writes a first draft from the contact's log and state: `--kind auto` picks intro (never contacted), nudge (first or second, by unanswered count), thank-you (an interview in the last day), owe (a promise is open: deliver it), occasion (one within a week), reconnect (going cold) or check-in. Force one with `--kind`. `--channel linkedin` drops the subject and signature and warns over 300 characters. It fills names, dates, the role and the last thing said, leaves `[brackets]` for what only the user knows, and gives a `mailto:` link that opens their mail app with the draft (nothing is sent). Always fill or remove every bracket and adjust the tone before showing it; the script's output is a skeleton, the templates below are the standard.

## Templates

**Follow-up after applying or sending a resume** (to a recruiter, ~5 to 7 days later)
> Subject: Re: [role]
> Hi [name], following up on the [role] role I sent my resume for on [date]. I'm still very interested, especially in [one specific thing about the team or stack]. Is there an update on next steps, or anything else you need from me?
> Thanks, [user]

**Second nudge** (~1 to 2 weeks after the first, same thread)
> Hi [name], one more note on [role]. If the position is filled or on hold, no problem at all, a quick word either way helps me plan. And if there's another opening on your desk that fits [2-3 word skill summary], I'd be glad to hear about it.

After this one: no more nudges. Suggest pausing or archiving.

**Thank-you after an interview** (same day)
> Subject: Thank you, [role] interview
> Hi [name], thank you for your time today. I enjoyed talking about [specific topic from the interview], and it made me more excited about [team/product]. [One sentence tying the user's experience to a need they mentioned.] Looking forward to hearing about next steps.

**Post-interview check-in** (decision date + 2 business days)
> Hi [name], I wanted to check in on the [role] process after my [onsite/final round] on [date]. I'm still very interested. Is there an updated timeline?

**Referral ask** (to someone who knows the user's work)
> Hi [name], I'm applying for [role] on [team] at [company] ([link]). Given we worked together on [project], would you be comfortable referring me? I've attached my resume and a 3-line summary you can paste into the referral form. No worries at all if the timing isn't right.

Always attach or paste the 3-line summary so the referrer has nothing to write.

**Following up on a promised intro or referral**
> Hi [name], thanks again for offering to [intro me to X / refer me] when we talked on [date]. [Role/team] just opened ([link]); would now be a good time? Happy to send anything that makes it easier.

**Reconnect** (going cold; give first)
> Hi [name], saw [their news: new role, launch, post] and wanted to say congrats. [One line on what the user has been up to.] Would love to catch up for 20 minutes sometime this month if you're up for it.

If there is no news to mention, lead with a short genuine update instead; never fake one.

**LinkedIn connection note** (under 300 characters)
> Hi [name], I'm a [title] working on [area]. I saw your post about [topic] / I applied for [role] at [company] and would value connecting. Thanks!

**Reply to a recruiter post** (from the job tracker's Reach out rows)
> Subject: [role from the post]: [user], [visa/work-auth if the post asked], [location]
> Hi [name], I saw your post for a [role] ([client/location if given]). I have [N] years with [the 2-3 skills the post asks for], most recently [one concrete result]. Resume attached. I'm available [start/notice] and open to [remote/onsite/contract terms]. Could we set up a quick call?

Answer every requirement the post states (work authorization, rate, location) in the first message; recruiters skip replies that make them ask.

**Gracious close** (after a rejection)
> Hi [name], thanks for letting me know, and for your help through the process. I'd love to stay in touch for future roles on your team.

Then status `paused` with a follow-up in 90 days, or `archived` if the user prefers.

## Tone by relationship

- **Recruiter**: brisk, scannable, all facts up front. They want to place the user, so make it easy.
- **Hiring manager**: about the work and the team's problem, not the user's need for a job.
- **Referral / former colleague**: casual, specific memory, make the ask easy to decline.
- **Mentor**: update first, question second, gratitude without gushing.
- **Peer / event contact**: name the event and the topic within the first sentence.
