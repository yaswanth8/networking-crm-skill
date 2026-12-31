#!/usr/bin/env python3
"""Networking CRM helper: who to follow up with, logging a touch, importing job-search recruiters, calendar export.

Input file: {"contacts": [...], "settings": {...}} (a bare list of contacts also works).
Every contact is a dict shaped like the dashboard's `contacts/<id>` doc (see SKILL.md section 4).

Usage:
  crm.py FILE [--today YYYY-MM-DD] [--days 7] [--md]
      Report. JSON by default: {"contacts": [...updated...], "overdue", "due", "reachOut", "nudge", "stop",
      "cold", "duplicates", "remind", "counts"}. --md prints a short human summary instead.
  crm.py FILE --log ID --summary "..." [--channel email] [--dir out|in] [--on DATE] [--next DATE] [--write]
      Record a conversation. Prints the updated contact (with --write, also saves FILE).
  crm.py FILE --import-tracker ROWS.json [--today DATE] [--write]
      Turn us-job-search-automation tracker rows that carry a recruiter (contactName/contactEmail/contactUrl...)
      into contacts, merging with ones already in FILE. Prints {"added", "updated", "skipped"}.
  crm.py FILE --ics OUT.ics [--today DATE]
      Calendar file with one all-day "Follow up" event per contact that has a next date.
  crm.py FILE --log ID ... --owe "send portfolio" [--owe-by DATE]
      Also record something the user promised this person; it shows under "owe" until done.
  crm.py FILE --done ID [--what "portfolio"] [--write]
      Mark what the user owes that contact as done: the promise matching --what, or all of them.
  crm.py FILE --top 3 [--md]
      The few people most worth a message today, across every list, with the reason and the draft kind.
  crm.py FILE --merge KEEP OTHER [--write]
      Fold a duplicate into the contact to keep (logs, promises, jobs, tags). Prints {"contact", "delete"}.
  crm.py FILE --brief ID [--today DATE]
      Prep brief before a call or meeting: who, how you met, timeline, open promises both ways, jobs.
  crm.py FILE --who-at COMPANY [--today DATE]
      Who the user knows at a company (current company, jobs, tags), strongest relationship first:
      the people to ask for a referral or intro.
  crm.py FILE --occasions [--days 30] [--today DATE] [--md]
      Birthdays, work anniversaries, weddings and other dates saved on contacts, with the gift order-by date,
      budget, ideas and what was given before.
  crm.py FILE --draft ID [--kind auto|intro|follow-up|nudge|thank-you|check-in|reconnect|owe|occasion|referral-ask]
         [--channel email|linkedin] [--md]
      A first draft from the contact's log: subject, body and a mailto: link (opens the user's mail app,
      sends nothing). --kind auto picks from the contact's state. Claude polishes it; the user sends it.

  crm.py FILE --connections Connections.csv --who-at COMPANY [--add] [--write]
      Search the user's own LinkedIn export (Settings > Data privacy > Get a copy of your data > Connections)
      next to the saved contacts. Nothing is stored unless --add, which saves only that company's matches,
      paused (no follow-up nagging) until the user reaches out.
  crm.py FILE --stats [--days 90] [--today DATE] [--md]
      What gets answered: messages sent, reply rate by channel and relationship, usual days to a reply.

Occasions live on a contact: "occasions": [{"what": "birthday", "date": "03-14" (yearly) or "2027-06-12" (once),
  "gift": true, "budget": 50, "ideas": ["..."], "given": [{"year": 2025, "gift": "..."}], "remindDays": 7}]
settings: "giftLeadDays" (default 7, shipping time before a gift date), "userName" (signs drafts).

Rules (same as assets/networking-crm.html):
  * nextFollowUp missing -> lastContact + cadence (status new -> today, it still needs a first message).
  * After an outbound message we wait replyWaitDays (default 7) for an answer, then nudge.
  * maxNudges (default 2) follow-ups without a reply -> "stop": suggest pausing, never a 4th message.
  * No contact for 2x the cadence on an active relationship -> "cold" (listed there instead of overdue).
Never sends anything. Stdlib only.
"""
import argparse
import csv
import datetime as dt
import io
import json
import re
import sys
from pathlib import Path

CADENCE = {"recruiter": 14, "hiring-manager": 10, "referral": 21, "colleague": 60, "peer": 45,
           "mentor": 45, "investor": 30, "client": 30, "friend": 90, "other": 30}
OPEN = {"new", "active", "waiting"}
CHANNELS = {"email", "linkedin", "phone", "text", "call", "meeting", "coffee", "event", "other"}


def d(s):
    if not s:
        return None
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(s))
    try:
        return dt.date(int(m[1]), int(m[2]), int(m[3])) if m else None
    except ValueError:  # Feb 30: treat a mistyped date as missing
        return None


def num(v, default):
    """A setting that may be 0 on purpose."""
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def words(s):
    return f" {re.sub(r'[^a-z0-9]+', ' ', str(s or '').lower()).strip()} "


def iso(x):
    return x.isoformat() if x else None


def slug(s):
    s = re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")[:40]
    return s or "contact"


def load(path):
    p = Path(path)
    data = json.loads(p.read_text()) if p.exists() and p.read_text().strip() else {}
    if isinstance(data, list):
        data = {"contacts": data}
    data.setdefault("contacts", [])
    data.setdefault("settings", {})
    used = {c["id"] for c in data["contacts"] if c.get("id")}
    for i, c in enumerate(data["contacts"]):
        if not c.get("id"):
            base = slug(c.get("name") or f"contact-{i + 1}")
            c["id"], n = base, 2
            while c["id"] in used:
                c["id"], n = f"{base}-{n}", n + 1
            used.add(c["id"])
        c.setdefault("log", [])
        c.setdefault("status", "active")
    return data


def cadence(c, st):
    if str(c.get("cadenceDays") or "").strip().isdigit():
        return int(c["cadenceDays"])
    custom = st.get("cadence") or {}
    rel = c.get("relationship") or "other"
    return int(custom.get(rel) or CADENCE.get(rel, CADENCE["other"]))


def trailing_out(c):
    """Messages sent since they last answered (0 if the last word was theirs)."""
    n = 0
    for e in sorted(c.get("log") or [], key=lambda e: e.get("date") or ""):
        n = n + 1 if e.get("dir", "out") == "out" else 0
    return n


def last_contact(c):
    dates = [d(e.get("date")) for e in c.get("log") or []]
    dates = [x for x in dates if x]
    lc = d(c.get("lastContact"))
    if lc:
        dates.append(lc)
    return max(dates) if dates else None


def normalize(c, st, today):
    """Fill derived fields in place: lastContact, nextFollowUp, status."""
    lc = last_contact(c)
    c["lastContact"] = iso(lc)
    if c.get("status") in OPEN and not d(c.get("nextFollowUp")):
        if c.get("status") == "new" or not lc:
            c["nextFollowUp"] = iso(today)
        else:
            wait = num(st.get("replyWaitDays"), 7)
            c["nextFollowUp"] = iso(lc + dt.timedelta(days=wait if c["status"] == "waiting" else cadence(c, st)))
    return c


def key_set(c):
    keys = set()
    if c.get("email"):
        keys.add("e:" + c["email"].strip().lower())
    url = (c.get("linkedin") or "").strip().lower().rstrip("/")
    m = re.search(r"linkedin\.com/in/([^/?#]+)", url)
    if m:
        keys.add("l:" + m[1])
    if c.get("name"):
        keys.add("n:" + re.sub(r"\W+", " ", c["name"].lower()).strip() + "|" + re.sub(r"\W+", " ", (c.get("company") or "").lower()).strip())
    return keys


def duplicates(contacts):
    seen, out = {}, []
    for c in contacts:
        if c.get("status") == "archived":
            continue
        for k in key_set(c):
            if k in seen and seen[k] != c["id"]:
                pair = sorted([seen[k], c["id"]])
                if pair not in out:
                    out.append(pair)
            seen.setdefault(k, c["id"])
    return out


def report(data, today, days):
    st = data["settings"]
    max_n = num(st.get("maxNudges"), 2)
    r = {k: [] for k in ("overdue", "due", "reachOut", "nudge", "stop", "cold")}
    for c in data["contacts"]:
        normalize(c, st, today)
        if c.get("status") not in OPEN:
            continue
        nf, lc = d(c.get("nextFollowUp")), d(c.get("lastContact"))
        row = {"id": c["id"], "name": c.get("name"), "company": c.get("company"), "relationship": c.get("relationship"),
               "nextFollowUp": c.get("nextFollowUp"), "lastContact": c.get("lastContact")}
        outs = trailing_out(c)
        if c["status"] == "new":
            r["reachOut"].append(row)
            continue
        if c["status"] == "waiting" and outs > max_n:
            r["stop"].append({**row, "unanswered": outs})
            continue
        if nf and nf < today:
            row["daysLate"] = (today - nf).days
        if c["status"] == "waiting" and nf and nf <= today:
            r["nudge"].append({**row, "unanswered": outs, "nudgeNo": outs})
        elif c["status"] == "active" and lc and (today - lc).days > 2 * cadence(c, st):
            r["cold"].append({**row, "daysSince": (today - lc).days})
        elif nf and nf < today:
            r["overdue"].append(row)
        elif nf and nf <= today + dt.timedelta(days=days):
            r["due"].append({**row, "inDays": (nf - today).days})
    for k in r:
        r[k].sort(key=lambda x: (x.get("nextFollowUp") or "", x.get("name") or ""))
    r["duplicates"] = duplicates(data["contacts"])
    r["remind"] = ([{"id": x["id"], "why": "nudge"} for x in r["nudge"]] + [{"id": x["id"], "why": "overdue"} for x in r["overdue"]]
                   + [{"id": x["id"], "why": "due-today"} for x in r["due"] if x["inDays"] == 0]
                   + [{"id": x["id"], "why": "stop"} for x in r["stop"]])
    r["owe"] = sorted(({"id": c["id"], "name": c.get("name"), "company": c.get("company"), "what": o.get("what"),
                        "by": o.get("by"), "late": bool(d(o.get("by")) and d(o.get("by")) < today)}
                       for c in data["contacts"] if c.get("status") != "archived"
                       for o in c.get("owe") or [] if not o.get("done")), key=lambda x: x["by"] or "9999")
    r["remind"] += [{"id": x["id"], "why": "owe"} for x in r["owe"] if x["by"] and d(x["by"]) <= today + dt.timedelta(days=1)]
    r["occasions"] = occasions(data, today, max(days, 14))
    r["remind"] += [{"id": x["id"], "why": "occasion"} for x in r["occasions"]
                    if x["inDays"] <= x["remindDays"] or (x.get("orderBy") and d(x["orderBy"]) <= today)]
    r["counts"] = {k: len(r[k]) for k in ("overdue", "due", "reachOut", "nudge", "stop", "cold", "owe", "occasions")}
    r["counts"]["active"] = sum(1 for c in data["contacts"] if c.get("status") in OPEN)
    r["contacts"] = data["contacts"]
    return r


# ---------- occasions ----------

def next_occasion(o, today):
    """Next date of an occasion: "MM-DD" repeats yearly, "YYYY-MM-DD" repeats yearly unless yearly is false."""
    raw = str(o.get("date") or "")
    m = re.fullmatch(r"(?:(\d{4})-)?(\d{2})-(\d{2})", raw[:10])
    if not m:
        return None
    mo, dy = int(m[2]), int(m[3])
    if m[1] and o.get("yearly") is False:
        x = dt.date(int(m[1]), mo, dy)
        return x if x >= today else None
    for y in (today.year, today.year + 1):
        try:
            x = dt.date(y, mo, dy)
        except ValueError:  # Feb 29
            x = dt.date(y, 2, 28)
        if x >= today:
            return x
    return None


def occasions(data, today, days=30):
    st = data["settings"]
    lead = num(st.get("giftLeadDays"), 7)
    out = []
    for c in data["contacts"]:
        if c.get("status") == "archived":
            continue
        for o in c.get("occasions") or []:
            when = next_occasion(o, today)
            if not when or (when - today).days > days:
                continue
            given = sorted(o.get("given") or [], key=lambda g: g.get("year") or 0)
            row = {"id": c["id"], "name": c.get("name"), "what": o.get("what") or "occasion", "date": iso(when),
                   "inDays": (when - today).days, "remindDays": num(o.get("remindDays"), 7),
                   "gift": bool(o.get("gift")), "budget": o.get("budget"), "ideas": o.get("ideas") or [],
                   "lastGift": given[-1].get("gift") if given else None,
                   "pastGifts": [g.get("gift") for g in given]}
            if o.get("gift"):
                row["orderBy"] = iso(max(today, when - dt.timedelta(days=lead)))
            out.append(row)
    return sorted(out, key=lambda x: x["date"])


def occasions_md(rows, today):
    if not rows:
        return "No birthdays or other occasions in that window."
    out = []
    for x in rows:
        line = f"- {fmt_day(x['date'])}: {x['name']}'s {x['what']} " + ("(today)" if x["inDays"] == 0 else f"(in {x['inDays']} days)")
        if x["gift"]:
            line += f". Gift: order by {fmt_day(x['orderBy'])}" + (f", budget {x['budget']}" if x.get("budget") else "")
            if x["ideas"]:
                line += f", ideas: {', '.join(x['ideas'][:3])}"
            if x["lastGift"]:
                line += f" (last time: {x['lastGift']}; pick something different)"
        out.append(line + ".")
    return "\n".join(out)


# ---------- drafts ----------

INTERVIEW = re.compile(r"\b(interview|onsite|on-site|final round|panel|phone screen)\b", re.I)


def pick_kind(c, st, today):
    if any(not o.get("done") for o in c.get("owe") or []):
        return "owe"
    if any((x := next_occasion(o, today)) and (x - today).days <= 7 for o in c.get("occasions") or []):
        return "occasion"
    log_ = sorted(c.get("log") or [], key=lambda e: e.get("date") or "")
    last = log_[-1] if log_ else None
    if last and INTERVIEW.search(last.get("summary", "")) and d(last.get("date")) and (today - d(last["date"])).days <= 1:
        return "thank-you"
    if c.get("status") == "new" or not log_:
        return "referral-ask" if c.get("relationship") in ("referral", "colleague", "friend") and c.get("jobs") else "intro"
    outs = trailing_out(c)
    if c.get("status") == "waiting" and outs:
        return "stop" if outs > num(st.get("maxNudges"), 2) else "nudge"
    lc = last_contact(c)
    if lc and (today - lc).days > 2 * cadence(c, st):
        return "reconnect"
    return "check-in"


def draft(data, cid, kind, channel, today):
    st = data["settings"]
    c = next((x for x in data["contacts"] if x["id"] == cid), None)
    if not c:
        sys.exit(f"no contact with id {cid!r}")
    kind = pick_kind(c, st, today) if kind in (None, "auto") else kind
    first = (c.get("name") or "there").split()[0]
    me = st.get("userName") or "[your name]"
    job = (c.get("jobs") or [{}])[-1]
    role = job.get("title")
    company = job.get("company") or c.get("company") or "[company]"
    log_ = sorted(c.get("log") or [], key=lambda e: e.get("date") or "")
    last = log_[-1] if log_ else {}
    when = fmt_day(last.get("date")) if last.get("date") else "[date]"
    gist = (last.get("summary") or "").rstrip(".")
    owed = [o["what"] for o in c.get("owe") or [] if not o.get("done")]
    occ = next((o for o in c.get("occasions") or [] if next_occasion(o, today) and (next_occasion(o, today) - today).days <= 7), None)
    nudge_no = trailing_out(c)
    subject, body = (f"Re: {role}" if role else "Following up"), ""
    the_role = role or "the role"
    if kind == "stop":
        return {"id": cid, "kind": "stop", "note": f"{nudge_no} messages without a reply. Suggest pausing this contact instead of another nudge."}
    if kind == "intro":
        subject = f"{role or '[role]'}: {me}"
        body = (f"Hi {first},\n\nI came across {('the ' + role + ' role') if role else '[the role or your post]'} at {company}. I have [N] years with "
                "[the 2-3 skills it asks for], most recently [one concrete result]. Resume attached. "
                "[Work authorization, location or rate if the post asked.] Could we set up a quick call?")
    elif kind == "follow-up":
        subject = f"{role or '[role]'}: {me}"
        body = (f"Hi {first},\n\nFollowing up on {('the ' + role + ' role') if role else '[the role]'} at {company}" + (f" ({gist.lower()} on {when})" if gist else "")
                + f". I'm still very interested, especially in [one specific thing about the team or stack]. "
                "Is there an update on next steps, or anything else you need from me?")
    elif kind == "nudge" and nudge_no >= 2:
        body = (f"Hi {first},\n\nOne more note on {the_role}. If the position is filled or on hold, no problem at all; a quick word either way "
                "helps me plan. And if something else on your desk fits [2-3 word skill summary], I'd be glad to hear about it.")
    elif kind == "nudge":
        body = (f"Hi {first},\n\nFollowing up on my note from {when}" + (f" ({gist[0].lower() + gist[1:]})" if gist else "")
                + (f". Is there an update on {role}, or anything else you need from me?" if role else ". Is there an update, or anything else you need from me?"))
    elif kind == "thank-you":
        subject = f"Thank you, {role} interview" if role else "Thank you for today"
        body = (f"Hi {first},\n\nThank you for your time today. I enjoyed talking about [specific topic], and it made me more excited about "
                f"{company}. [One sentence tying your experience to a need they mentioned.] Looking forward to hearing about next steps.")
    elif kind == "owe":
        subject = f"Re: {owed[0]}" if owed else subject
        body = (f"Hi {first},\n\nAs promised" + (f" when we talked on {when}" if last else "") + f", here is {owed[0] if owed else '[what you promised]'}: "
                "[link or attachment]. " + ("Happy to send anything else that helps." if c.get("relationship") != "friend" else ""))
    elif kind == "occasion":
        what = (occ or {}).get("what", "occasion")
        subject = {"birthday": "Happy birthday!", "work-anniversary": "Happy work anniversary!"}.get(what, f"Congratulations, {first}!")
        body = (f"Hi {first},\n\n" + {"birthday": "Happy birthday! Hope the year ahead is a great one.",
                                       "work-anniversary": f"Happy work anniversary at {c.get('company') or 'the company'}! [One line on something they did that you noticed.]"}
                .get(what, f"Congratulations on the {what}! [One personal line.]") + " [Optional: a short update or a 'let's catch up soon'.]")
    elif kind == "reconnect":
        subject = f"Catching up, {first}"
        body = (f"Hi {first},\n\nSaw [their news: new role, launch, post] and wanted to say congrats. [One line on what you've been up to.] "
                "Would you be up for a 20-minute catch-up sometime this month?")
    elif kind == "referral-ask":
        subject = f"Referral for {role or '[role]'} at {company}?"
        body = (f"Hi {first},\n\nI'm applying for {role or '[role]'} at {company}" + (f" ({job['url']})" if job.get("url") else "")
                + ". Given [how you know each other], would you be comfortable referring me? I've put a 3-line summary below you can paste into "
                "the referral form. No worries at all if the timing isn't right.\n\n[3-line summary]")
    else:  # check-in
        subject = f"Checking in, {first}"
        body = (f"Hi {first},\n\nIt's been a little while since " + (f"we talked about {gist[0].lower() + gist[1:]}" if gist else "we last talked")
                + ". [One line of news or something useful for them.] [One easy ask, or none.]")
    sign = {"occasion": "", "thank-you": "Best,\n"}.get(kind, "Thanks,\n")
    body += f"\n\n{sign}{me}"
    if channel == "linkedin":
        body = body[: body.rindex("\n\n")]
        body = re.sub(r"^(Hi [^,\n]+,)\n\n(\w)", lambda m: m[1] + " " + (m[2].lower() if m[2] != "I" else m[2]), body).replace("\n\n", " ").strip()
    from urllib.parse import quote
    out = {"id": cid, "name": c.get("name"), "kind": kind, "channel": channel, "to": c.get("email"),
           "subject": subject if channel == "email" else None, "body": body, "chars": len(body),
           "blanks": re.findall(r"\[[^\]]+\]", body)}
    if channel == "email" and c.get("email"):
        out["mailto"] = f"mailto:{quote(c['email'])}?subject={quote(subject)}&body={quote(body)}"
    if channel == "linkedin" and len(body) > 300:
        out["warning"] = "over LinkedIn's 300-character note limit: shorten it or send as a message"
    return out


def draft_md(x):
    if x["kind"] == "stop":
        return x["note"]
    out = [f"**{x['kind'].replace('-', ' ').capitalize()} for {x['name']}**", ""]
    if x.get("subject"):
        out.append(f"Subject: {x['subject']}")
        out.append("")
    out += ["```", x["body"], "```"]
    if x.get("blanks"):
        out.append(f"Fill in: {', '.join(x['blanks'])}")
    if x.get("warning"):
        out.append(x["warning"])
    if x.get("mailto"):
        out.append(f"[Open in your mail app]({x['mailto']})")
    return "\n".join(out)


def fmt_day(s):
    x = d(s)
    return f"{x:%b} {x.day}" if x else "?"


def md(r, data, today):
    by = {c["id"]: c for c in data["contacts"]}
    who = lambda x: x["name"] + (f" ({x['company']})" if x.get("company") else "")

    def last(x, with_date=True):
        log = sorted(by[x["id"]].get("log") or [], key=lambda e: e.get("date") or "")
        if not log:
            return ""
        s = log[-1].get("summary") or ""
        s = s if len(s) <= 80 else s[:79].rsplit(" ", 1)[0] + "..."
        return f' (last: "{s}"' + (f", {fmt_day(log[-1].get('date'))})" if with_date else ")")
    out = []
    if r.get("owe"):
        out.append("**You owe**")
        out += [f"- {who(x)}: {x['what']}" + (f" (by {fmt_day(x['by'])}{', late' if x['late'] else ''})" if x["by"] else "") for x in r["owe"]]
    if r["nudge"]:
        out.append("**Nudge** (no reply yet)")
        out += [f"- {who(x)}: no reply since {fmt_day(x['lastContact'])}, nudge {x['nudgeNo']} of {num(data['settings'].get('maxNudges'), 2)}{last(x, False)}" for x in r["nudge"]]
    if r["overdue"]:
        out.append("**Overdue follow-ups**")
        out += [f"- {who(x)}: was due {fmt_day(x['nextFollowUp'])}, {x['daysLate']} days ago{last(x)}" for x in r["overdue"]]
    if r["due"]:
        out.append("**Coming up**")
        out += [f"- {fmt_day(x['nextFollowUp'])}: {who(x)}" + (" (today)" if x["inDays"] == 0 else "") for x in r["due"]]
    if r["reachOut"]:
        out.append("**Not contacted yet**")
        out += [f"- {who(x)}" for x in r["reachOut"]]
    if r["stop"]:
        out.append("**Stop nudging** (pause or archive?)")
        out += [f"- {who(x)}: {x['unanswered']} messages without a reply" for x in r["stop"]]
    if r["cold"]:
        out.append("**Going cold**")
        out += [f"- {who(x)}: last talked {x['daysSince']} days ago{last(x, False)}" for x in r["cold"]]
    if r.get("occasions"):
        out.append("**Occasions**")
        out.append(occasions_md(r["occasions"], today))
    if r["duplicates"]:
        out.append("**Possible duplicates**: " + "; ".join(" and ".join(p) for p in r["duplicates"]))
    if not out:
        nxt = sorted((c for c in data["contacts"] if c.get("status") in OPEN and c.get("nextFollowUp")), key=lambda c: c["nextFollowUp"])
        out.append("Nobody to follow up with right now." + (f" Next: {nxt[0]['name']} on {fmt_day(nxt[0]['nextFollowUp'])}." if nxt else ""))
    return "\n".join(out)


def log(data, cid, summary, channel, direction, on, nxt, today, owe=None, owe_by=None):
    st = data["settings"]
    c = next((x for x in data["contacts"] if x["id"] == cid), None)
    if not c:
        sys.exit(f"no contact with id {cid!r}")
    on = on or today
    channel = channel if channel in CHANNELS else "other"
    c["log"].append({"date": iso(on), "channel": channel, "dir": direction, "summary": summary[:500]})
    c["log"].sort(key=lambda e: e.get("date") or "")
    c["lastContact"] = iso(last_contact(c))
    if direction == "out":
        c["status"] = "waiting"
        default = on + dt.timedelta(days=num(st.get("replyWaitDays"), 7))
    else:
        c["status"] = "active"
        default = on + dt.timedelta(days=cadence(c, st))
    c["nextFollowUp"] = iso(nxt or default)
    if owe:
        c.setdefault("owe", []).append({"what": owe[:200], "by": iso(owe_by), "since": iso(on), "done": False})
        if owe_by and d(c["nextFollowUp"]) > owe_by:
            c["nextFollowUp"] = iso(owe_by)
    c["updated"] = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return c


def strength(c, today):
    """0-100: replies from them, recency, and relationship type. Rough, for ranking only."""
    ins = sum(1 for e in c.get("log") or [] if e.get("dir") == "in")
    lc = last_contact(c)
    recency = max(0, 40 - (today - lc).days // 9) if lc else 0
    rel = {"referral": 20, "mentor": 20, "colleague": 18, "hiring-manager": 15, "friend": 15, "peer": 12,
           "recruiter": 10, "client": 10, "investor": 8}.get(c.get("relationship"), 5)
    return min(100, recency + min(ins, 4) * 10 + rel)


def who_at(data, company, today):
    q = words(company)
    hit = lambda s: q.strip() and q in words(s)  # whole words: "Meta" is not "Metabase"
    out = []
    for c in data["contacts"]:
        if c.get("status") == "archived":
            continue
        via = "works there" if hit(c.get("company")) else ("job there" if any(hit(j.get("company")) for j in c.get("jobs") or [])
                                                          else ("tag" if any(hit(t) for t in c.get("tags") or []) else None))
        if via:
            out.append({"id": c["id"], "name": c.get("name"), "title": c.get("title"), "relationship": c.get("relationship"),
                        "via": via, "lastContact": iso(last_contact(c)), "strength": strength(c, today)})
    return sorted(out, key=lambda x: (x["via"] != "works there", -x["strength"]))


def read_connections(path):
    """LinkedIn's Connections.csv: a few note lines, then First Name, Last Name, URL, Email Address, Company, Position, Connected On."""
    lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    start = next((i for i, l in enumerate(lines) if l.lower().startswith("first name")), None)
    if start is None:
        sys.exit("this is not a LinkedIn Connections.csv: no 'First Name' header row")
    out = []
    for r in csv.DictReader(io.StringIO("\n".join(lines[start:]))):
        r = {(k or "").strip().lower(): (v or "").strip() for k, v in r.items() if isinstance(v, str)}
        name = " ".join(x for x in (r.get("first name"), r.get("last name")) if x)
        if not name:
            continue
        try:
            on = dt.datetime.strptime(r.get("connected on", ""), "%d %b %Y").date().isoformat()
        except ValueError:
            on = None
        out.append({"name": name, "company": r.get("company") or None, "title": r.get("position") or None,
                    "linkedin": r.get("url") or None, "email": r.get("email address") or None, "connectedOn": on})
    return out


def connections_at(data, conns, company, add=False):
    """Export rows at a company that are not saved contacts yet; with add, save them paused."""
    q = words(company)
    known = set().union(*(key_set(c) for c in data["contacts"])) if data["contacts"] else set()
    ids = {c["id"] for c in data["contacts"]}
    found = []
    for c in conns:
        if not q.strip() or q not in words(c["company"]) or key_set(c) & known:
            continue
        found.append(c)
        if add:
            base = slug(c["name"])
            cid, i = base, 2
            while cid in ids:
                cid, i = f"{base}-{i}", i + 1
            ids.add(cid)
            on = f" on {c['connectedOn']}" if c["connectedOn"] else ""
            data["contacts"].append({"id": cid, "name": c["name"], "company": c["company"], "title": c["title"],
                                     "relationship": "other", "email": c["email"], "linkedin": c["linkedin"],
                                     "howMet": "LinkedIn connection" + on, "tags": ["linkedin"], "jobs": [], "status": "paused",
                                     "cadenceDays": None, "lastContact": None, "nextFollowUp": None, "log": [], "notes": "",
                                     "source": "linkedin-export"})
            c["id"] = cid
    return found


def outreach_stats(data, today, days=90):
    """A sent message counts as answered when they wrote back before the user's next one, within 30 days."""
    st = data["settings"]
    wait = num(st.get("replyWaitDays"), 7)
    since = today - dt.timedelta(days=days)
    by = {"channel": {}, "relationship": {}}
    sent = answered = pending = 0
    gaps = []
    for c in data["contacts"]:
        log_ = sorted((e for e in c.get("log") or [] if d(e.get("date"))), key=lambda e: e["date"])
        for i, e in enumerate(log_):
            on = d(e["date"])
            if e.get("dir", "out") != "out" or not since <= on <= today:
                continue
            nxt = log_[i + 1] if i + 1 < len(log_) else None
            got = bool(nxt and nxt.get("dir") == "in" and (d(nxt["date"]) - on).days <= 30)
            if not got and (today - on).days < wait:
                pending += 1  # too early to call
                continue
            sent += 1
            answered += got
            if got:
                gaps.append((d(nxt["date"]) - on).days)
            for k, v in (("channel", e.get("channel") or "other"), ("relationship", c.get("relationship") or "other")):
                row = by[k].setdefault(v, [0, 0])
                row[0] += 1
                row[1] += got
    gaps.sort()
    table = lambda rows: [{"name": k, "sent": n, "answered": g, "rate": round(100 * g / n)}
                          for k, (n, g) in sorted(rows.items(), key=lambda kv: (-kv[1][1] / kv[1][0], -kv[1][0]))]
    return {"days": days, "sent": sent, "answered": answered, "rate": round(100 * answered / sent) if sent else None,
            "pending": pending, "usualDaysToReply": gaps[len(gaps) // 2] if gaps else None,
            "byChannel": table(by["channel"]), "byRelationship": table(by["relationship"])}


def stats_md(s):
    if not s["sent"]:
        return f"No messages old enough to judge in the last {s['days']} days" + (f" ({s['pending']} still waiting)." if s["pending"] else ".")
    out = [f"{s['answered']} of {s['sent']} messages answered ({s['rate']}%) in the last {s['days']} days."
           + (f" Replies usually take {s['usualDaysToReply']} day{'s' if s['usualDaysToReply'] != 1 else ''}." if s["usualDaysToReply"] is not None else "")
           + (f" {s['pending']} more still waiting." if s["pending"] else "")]
    for title, rows in (("By channel", s["byChannel"]), ("By relationship", s["byRelationship"])):
        out += ["", f"| {title} | Sent | Answered |", "|---|---:|---:|"]
        out += [f"| {r['name']} | {r['sent']} | {r['answered']}" + (f" ({r['rate']}%)" if r["sent"] >= 5 else "") + " |" for r in rows]
    if s["sent"] < 10:
        out += ["", "Under 10 messages: too few to read much into."]
    return "\n".join(out)


def brief(data, cid, today):
    c = next((x for x in data["contacts"] if x["id"] == cid), None)
    if not c:
        sys.exit(f"no contact with id {cid!r}")
    log_ = sorted(c.get("log") or [], key=lambda e: e.get("date") or "")
    lc = last_contact(c)
    lines = [f"**{c.get('name')}**" + "".join(f", {x}" for x in (c.get("title"), c.get("company")) if x)
             + (f" · {c.get('relationship')}" if c.get("relationship") else ""),
             f"Met: {c.get('howMet') or 'not recorded'}." + (f" Last talked {fmt_day(iso(lc))} ({(today - lc).days} days ago)." if lc else ""),
             f"Relationship strength: {strength(c, today)}/100 ({sum(1 for e in log_ if e.get('dir') == 'in')} replies or talks)."]
    if log_:
        lines += ["", "Timeline:"] + [f"- {fmt_day(e.get('date'))} {e.get('channel', '')} {'→' if e.get('dir') == 'out' else '←'} {e.get('summary', '')}" for e in log_[-6:]]
    theirs = [e["summary"] for e in log_ if e.get("dir") == "in" and re.search(r"\b(will|'ll|going to|promised|offered|intro|refer)\b", e.get("summary", ""), re.I)]
    mine = [o["what"] for o in c.get("owe") or [] if not o.get("done")]
    if theirs or mine:
        lines += [""] + ([f"They said: " + "; ".join(theirs[-3:])] if theirs else []) + ([f"You owe: " + "; ".join(mine)] if mine else [])
    if c.get("jobs"):
        lines += ["", "Jobs: " + "; ".join(f"{j.get('title')} at {j.get('company')} ({j.get('status') or 'open'})" for j in c["jobs"])]
    if c.get("notes"):
        lines += ["", f"Notes: {c['notes']}"]
    return "\n".join(lines)


WHY_TOP = {"owe": (100, "owe"), "occasion": (70, "occasion"), "nudge": (60, "nudge"), "overdue": (50, "check-in"),
           "due": (40, "check-in"), "reachOut": (30, "intro"), "cold": (25, "reconnect")}


def top(r, data, today, n):
    """One ranked list across every bucket: at most one row per person, best reason first."""
    by = {c["id"]: c for c in data["contacts"]}
    best = {}

    def put(x, key, why, extra=0):
        base, kind = WHY_TOP[key]
        c = by[x["id"]]
        score = base + extra + strength(c, today) / 5 + (8 if c.get("jobs") else 0)
        if x["id"] not in best or best[x["id"]]["score"] < score:
            best[x["id"]] = {"id": x["id"], "name": x.get("name"), "company": c.get("company"), "kind": kind, "why": why, "score": round(score, 1)}
    for x in r["owe"]:
        by_ = d(x["by"])
        if not by_ or by_ <= today + dt.timedelta(days=3):
            put(x, "owe", f"you owe: {x['what']}" + (", late" if x["late"] else f", by {fmt_day(x['by'])}" if by_ else ""), 20 if x["late"] else 0)
    for x in r["occasions"]:
        if x["inDays"] <= 1:
            put(x, "occasion", f"{x['what']} " + ("today" if x["inDays"] == 0 else "tomorrow"))
    for x in r["nudge"]:
        put(x, "nudge", f"no reply since {fmt_day(x['lastContact'])}")
    for x in r["overdue"]:
        put(x, "overdue", f"was due {fmt_day(x['nextFollowUp'])}", min(x["daysLate"], 14) / 2)
    for x in r["due"]:
        if x["inDays"] == 0:
            put(x, "due", "due today")
    for x in r["reachOut"]:
        put(x, "reachOut", "not contacted yet")
    for x in r["cold"]:
        put(x, "cold", f"last talked {x['daysSince']} days ago")
    return sorted(best.values(), key=lambda x: (-x["score"], x["name"] or ""))[:n]


def merge(data, keep, other):
    """Fold one contact into another: both logs, promises, jobs and tags; blanks filled from the second."""
    a, b = (next((c for c in data["contacts"] if c["id"] == i), None) for i in (keep, other))
    if not a or not b or a is b:
        sys.exit("--merge needs two different contact ids: the one to keep, then the one to fold in")
    for k, uniq in (("log", ("date", "summary")), ("owe", ("what",)), ("jobs", ("company", "title", "url")), ("occasions", ("what", "date"))):
        seen, rows = set(), []
        for e in (a.get(k) or []) + (b.get(k) or []):
            key = tuple(str(e.get(f) or "").lower() for f in uniq)
            if key not in seen:
                seen.add(key)
                rows.append(e)
        if rows:
            a[k] = sorted(rows, key=lambda e: e.get("date") or "") if k == "log" else rows
    a["tags"] = list(dict.fromkeys((a.get("tags") or []) + (b.get("tags") or [])))
    notes = [x.strip() for x in (a.get("notes"), b.get("notes")) if x and x.strip()]
    a["notes"] = "\n".join(dict.fromkeys(notes))
    for k, v in b.items():
        if k not in ("id", "status", "nextFollowUp", "lastContact") and not a.get(k) and v:
            a[k] = v
    a["lastContact"] = iso(last_contact(a))
    dates = [x for x in (d(a.get("nextFollowUp")), d(b.get("nextFollowUp"))) if x]
    a["nextFollowUp"] = iso(min(dates)) if dates else None
    if a.get("status") == "new" and a.get("log"):
        a["status"] = "waiting" if trailing_out(a) else "active"
    data["contacts"].remove(b)
    return {"contact": a, "delete": other}


def rows_of(blob):
    if isinstance(blob, dict):
        for k in ("rows", "items", "jobs", "data"):
            if isinstance(blob.get(k), list):
                return blob[k]
        return [blob]
    return blob if isinstance(blob, list) else []


def import_tracker(data, rows, today):
    added, updated, skipped = [], [], 0
    index = {}
    for c in data["contacts"]:
        for k in key_set(c):
            index.setdefault(k, c)
    ids = {c["id"] for c in data["contacts"]}
    for row in rows_of(rows):
        name = (row.get("contactName") or "").strip()
        email = (row.get("contactEmail") or "").strip()
        url = (row.get("contactUrl") or "").strip()
        if not (name or email or url) or row.get("skipReason") == "Spam / duplicate":
            skipped += 1
            continue
        job = {k: row.get(s) for k, s in (("company", "company"), ("title", "title"), ("url", "url"))}
        job["status"] = row.get("status")
        cand = {"name": name or email or url, "company": row.get("company"), "email": email or None,
                "linkedin": url if "linkedin.com" in url else None}
        hit = next((index[k] for k in key_set(cand) if k in index), None)
        if hit:
            jobs = hit.setdefault("jobs", [])
            if job.get("url") and all(j.get("url") != job["url"] for j in jobs):
                jobs.append(job)
                updated.append(hit["id"])
            else:
                skipped += 1
            for f, v in (("email", cand["email"]), ("linkedin", cand["linkedin"]), ("phone", row.get("contactPhone")), ("title", row.get("contactTitle"))):
                if v and not hit.get(f):
                    hit[f] = v
            continue
        cid, i = slug(cand["name"]), 2
        while cid in ids:
            cid, i = f"{slug(cand['name'])}-{i}", i + 1
        ids.add(cid)
        c = {"id": cid, "name": cand["name"], "company": row.get("company"), "title": row.get("contactTitle"),
             "relationship": "recruiter", "email": cand["email"], "linkedin": cand["linkedin"] or (url or None),
             "phone": row.get("contactPhone") or None, "howMet": "Job search: " + " at ".join(x for x in (row.get("title"), row.get("company")) if x),
             "tags": ["job-search"], "jobs": [job], "status": "new", "cadenceDays": None, "lastContact": None,
             "nextFollowUp": iso(today), "log": [], "notes": "", "source": "job-tracker"}
        data["contacts"].append(c)
        for k in key_set(c):
            index.setdefault(k, c)
        added.append(cid)
    return {"added": added, "updated": sorted(set(updated)), "skipped": skipped}


def ics(data, today):
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    esc = lambda s: re.sub(r"([,;\\])", r"\\\1", str(s or "")).replace("\n", "\\n")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//networking-crm-skill//EN", "CALSCALE:GREGORIAN", "X-WR-CALNAME:Follow-ups"]
    for c in data["contacts"]:
        normalize(c, data["settings"], today)
        nf = d(c.get("nextFollowUp"))
        if c.get("status") not in OPEN or not nf:
            nf = None
        if nf:
            nf = max(nf, today)
        if nf:
            what = "Reach out to" if c["status"] == "new" else ("Nudge" if c["status"] == "waiting" else "Follow up with")
            lines += ["BEGIN:VEVENT", f"UID:{c['id']}-{nf:%Y%m%d}@networking-crm", f"DTSTAMP:{stamp}",
                      f"DTSTART;VALUE=DATE:{nf:%Y%m%d}", f"DTEND;VALUE=DATE:{nf + dt.timedelta(days=1):%Y%m%d}",
                      "SUMMARY:" + esc(f"{what} {c.get('name')}" + (f" ({c['company']})" if c.get("company") else "")),
                      "DESCRIPTION:" + esc(c.get("howMet") or c.get("notes") or "Ask Claude to draft the message."),
                      "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Follow up", "TRIGGER:PT9H", "END:VALARM", "END:VEVENT"]
        for i, o in enumerate(c.get("occasions") or []):
            when = next_occasion(o, today)
            if not when:
                continue
            yearly = o.get("yearly") is not False
            lines += ["BEGIN:VEVENT", f"UID:{c['id']}-occ{i}@networking-crm", f"DTSTAMP:{stamp}",
                      f"DTSTART;VALUE=DATE:{when:%Y%m%d}", f"DTEND;VALUE=DATE:{when + dt.timedelta(days=1):%Y%m%d}"]
            lines += ["RRULE:FREQ=YEARLY"] if yearly else []
            lines += ["SUMMARY:" + esc(f"{c.get('name')}: {o.get('what') or 'occasion'}"),
                      "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Occasion coming up",
                      f"TRIGGER:-P{num(o.get('remindDays'), 7)}D", "END:VALARM", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("file")
    ap.add_argument("--today")
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--md", action="store_true")
    ap.add_argument("--log")
    ap.add_argument("--summary", default="")
    ap.add_argument("--channel", default="email")
    ap.add_argument("--dir", choices=["out", "in"], default="out")
    ap.add_argument("--on")
    ap.add_argument("--next")
    ap.add_argument("--import-tracker")
    ap.add_argument("--ics")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--owe")
    ap.add_argument("--owe-by")
    ap.add_argument("--done")
    ap.add_argument("--what", help="with --done: only the promise containing this text")
    ap.add_argument("--top", type=int)
    ap.add_argument("--merge", nargs=2, metavar=("KEEP", "OTHER"))
    ap.add_argument("--brief")
    ap.add_argument("--who-at")
    ap.add_argument("--occasions", action="store_true")
    ap.add_argument("--connections")
    ap.add_argument("--add", action="store_true")
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--draft")
    ap.add_argument("--kind", default="auto")
    a = ap.parse_args(argv)
    today = d(a.today) or dt.date.today()
    data = load(a.file)
    if a.brief:
        print(brief(data, a.brief, today))
        return 0
    if a.occasions:
        rows = occasions(data, today, max(a.days, 30) if a.days == 7 else a.days)
        print(occasions_md(rows, today) if a.md else json.dumps(rows, indent=1))
        return 0
    if a.draft:
        x = draft(data, a.draft, a.kind, "linkedin" if a.channel == "linkedin" else "email", today)
        print(draft_md(x) if a.md else json.dumps(x, indent=1))
        return 0
    if a.stats:
        s = outreach_stats(data, today, 90 if a.days == 7 else a.days)
        print(stats_md(s) if a.md else json.dumps(s, indent=1))
        return 0
    if a.connections:
        if not a.who_at:
            sys.exit("--connections needs --who-at COMPANY")
        saved = who_at(data, a.who_at, today)
        found = connections_at(data, read_connections(a.connections), a.who_at, a.add)
        if a.add and a.write:
            Path(a.file).write_text(json.dumps(data, indent=1) + "\n")
        print(json.dumps({"saved": saved, "linkedin": found}, indent=1))
        return 0
    if a.who_at:
        print(json.dumps(who_at(data, a.who_at, today), indent=1))
        return 0
    if a.done:
        c = next((x for x in data["contacts"] if x["id"] == a.done), None)
        if not c:
            sys.exit(f"no contact with id {a.done!r}")
        todo = [o for o in c.get("owe") or [] if not o.get("done") and (not a.what or a.what.lower() in str(o.get("what")).lower())]
        if a.what and not todo:
            sys.exit(f"no open promise to {c.get('name')} matching {a.what!r}")
        for o in todo:
            o["done"] = True
        out = c
    elif a.merge:
        out = merge(data, *a.merge)
    elif a.log:
        out = log(data, a.log, a.summary, a.channel, a.dir, d(a.on), d(a.next), today, a.owe, d(a.owe_by))
    elif a.import_tracker:
        out = import_tracker(data, json.loads(Path(a.import_tracker).read_text()), today)
    elif a.ics:
        Path(a.ics).write_bytes(ics(data, today).encode())
        print(f"wrote {a.ics}")
        return 0
    else:
        r = report(data, today, a.days)
        if a.top:
            rows = top(r, data, today, a.top)
            print("\n".join(f"{i}. {x['name']}" + (f" ({x['company']})" if x["company"] else "") + f": {x['why']} [{x['kind']}]" for i, x in enumerate(rows, 1))
                  or "Nobody needs a message today." if a.md else json.dumps(rows, indent=1))
            return 0
        print(md(r, data, today) if a.md else json.dumps(r, indent=1))
        return 0
    if a.write:
        Path(a.file).write_text(json.dumps(data, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
