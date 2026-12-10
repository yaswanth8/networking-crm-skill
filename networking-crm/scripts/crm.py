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
  crm.py FILE --done ID [--write]
      Mark everything the user owes that contact as done.
  crm.py FILE --brief ID [--today DATE]
      Prep brief before a call or meeting: who, how you met, timeline, open promises both ways, jobs.
  crm.py FILE --who-at COMPANY [--today DATE]
      Who the user knows at a company (current company, jobs, tags), strongest relationship first:
      the people to ask for a referral or intro.

Rules (same as assets/networking-crm.html):
  * nextFollowUp missing -> lastContact + cadence (status new -> today, it still needs a first message).
  * After an outbound message we wait replyWaitDays (default 7) for an answer, then nudge.
  * maxNudges (default 2) follow-ups without a reply -> "stop": suggest pausing, never a 4th message.
  * No contact for 2x the cadence on an active relationship -> "cold" (listed there instead of overdue).
Never sends anything. Stdlib only.
"""
import argparse
import datetime as dt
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
    return dt.date(int(m[1]), int(m[2]), int(m[3])) if m else None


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
    for i, c in enumerate(data["contacts"]):
        c.setdefault("id", slug(c.get("name") or f"contact-{i + 1}"))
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
            wait = int(st.get("replyWaitDays") or 7)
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
    max_n = int(st.get("maxNudges") or 2)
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
    r["counts"] = {k: len(r[k]) for k in ("overdue", "due", "reachOut", "nudge", "stop", "cold", "owe")}
    r["counts"]["active"] = sum(1 for c in data["contacts"] if c.get("status") in OPEN)
    r["contacts"] = data["contacts"]
    return r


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
        out += [f"- {who(x)}: no reply since {fmt_day(x['lastContact'])}, nudge {x['nudgeNo']} of {int(data['settings'].get('maxNudges') or 2)}{last(x, False)}" for x in r["nudge"]]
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
        default = on + dt.timedelta(days=int(st.get("replyWaitDays") or 7))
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
    q = re.sub(r"\W+", " ", company.lower()).strip()
    hit = lambda s: q and q in re.sub(r"\W+", " ", str(s or "").lower())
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
            continue
        nf = max(nf, today)
        what = "Reach out to" if c["status"] == "new" else ("Nudge" if c["status"] == "waiting" else "Follow up with")
        lines += ["BEGIN:VEVENT", f"UID:{c['id']}-{nf:%Y%m%d}@networking-crm", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{nf:%Y%m%d}", f"DTEND;VALUE=DATE:{nf + dt.timedelta(days=1):%Y%m%d}",
                  "SUMMARY:" + esc(f"{what} {c.get('name')}" + (f" ({c['company']})" if c.get("company") else "")),
                  "DESCRIPTION:" + esc(c.get("howMet") or c.get("notes") or "Ask Claude to draft the message."),
                  "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Follow up", "TRIGGER:PT9H", "END:VALARM", "END:VEVENT"]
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
    ap.add_argument("--brief")
    ap.add_argument("--who-at")
    a = ap.parse_args(argv)
    today = d(a.today) or dt.date.today()
    data = load(a.file)
    if a.brief:
        print(brief(data, a.brief, today))
        return 0
    if a.who_at:
        print(json.dumps(who_at(data, a.who_at, today), indent=1))
        return 0
    if a.done:
        c = next((x for x in data["contacts"] if x["id"] == a.done), None)
        if not c:
            sys.exit(f"no contact with id {a.done!r}")
        for o in c.get("owe") or []:
            o["done"] = True
        out = c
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
        print(md(r, data, today) if a.md else json.dumps(r, indent=1))
        return 0
    if a.write:
        Path(a.file).write_text(json.dumps(data, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
