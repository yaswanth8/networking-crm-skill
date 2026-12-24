"""Tests for the networking-crm scripts. Run: python3 -m unittest discover -s tests -v"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "networking-crm" / "scripts"
SAMPLE = ROOT / "evals" / "files" / "contacts.json"


def run(*args, ok=True):
    p = subprocess.run([sys.executable, "-I", str(SCRIPTS / "crm.py"), *map(str, args)], capture_output=True, text=True)
    if ok and p.returncode:
        raise AssertionError(p.stderr or p.stdout)
    return p.stdout


def write(contacts, settings=None):
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump({"contacts": contacts, "settings": settings or {}}, f)
    f.close()
    return f.name


def report(contacts, today="2026-12-09", settings=None, *extra):
    return json.loads(run(write(contacts, settings), "--today", today, *extra))


def out(date, s="msg"):
    return {"date": date, "channel": "email", "dir": "out", "summary": s}


def inn(date, s="talk"):
    return {"date": date, "channel": "call", "dir": "in", "summary": s}


class Report(unittest.TestCase):
    def test_sample(self):
        r = json.loads(run(SAMPLE, "--today", "2026-12-09"))
        self.assertEqual([x["id"] for x in r["nudge"]], ["priya-shah"])
        self.assertEqual([x["id"] for x in r["overdue"]], ["marcus-lee", "jen-wu"])
        self.assertEqual([x["id"] for x in r["stop"]], ["tom-baker"])
        self.assertEqual([x["id"] for x in r["cold"]], ["ana-gomez"])
        self.assertEqual([x["id"] for x in r["reachOut"]], ["sam-rivera"])
        self.assertEqual(r["counts"]["active"], 6)

    def test_waiting_nudge_after_reply_wait(self):
        c = [{"id": "a", "name": "A", "relationship": "recruiter", "status": "waiting", "log": [out("2026-12-01")]}]
        self.assertEqual(report(c, "2026-12-07")["nudge"], [])
        r = report(c, "2026-12-08")
        self.assertEqual(r["nudge"][0]["nudgeNo"], 1)
        self.assertEqual(r["contacts"][0]["nextFollowUp"], "2026-12-08")

    def test_custom_reply_wait_and_max_nudges(self):
        c = [{"id": "a", "name": "A", "status": "waiting", "log": [out("2026-12-01"), out("2026-12-04")]}]
        r = report(c, "2026-12-09", {"replyWaitDays": 3, "maxNudges": 1})
        self.assertEqual([x["id"] for x in r["stop"]], ["a"])
        r = report(c, "2026-12-09", {"replyWaitDays": 3, "maxNudges": 2})
        self.assertEqual(r["nudge"][0]["nudgeNo"], 2)

    def test_reply_resets_nudge_count(self):
        c = [{"id": "a", "name": "A", "status": "waiting", "log": [out("2026-11-01"), out("2026-11-08"), out("2026-11-15"), inn("2026-11-20"), out("2026-11-25")]}]
        r = report(c)
        self.assertEqual(r["stop"], [])
        self.assertEqual(r["nudge"][0]["unanswered"], 1)

    def test_cadence_by_relationship_and_override(self):
        c = [{"id": "m", "name": "M", "relationship": "mentor", "status": "active", "log": [inn("2026-11-01")]},
             {"id": "r", "name": "R", "relationship": "recruiter", "status": "active", "log": [inn("2026-11-01")]},
             {"id": "x", "name": "X", "relationship": "recruiter", "cadenceDays": 30, "status": "active", "log": [inn("2026-11-01")]}]
        r = report(c, "2026-12-09", {"cadence": {"mentor": 50}})
        nf = {x["id"]: x["nextFollowUp"] for x in r["contacts"]}
        self.assertEqual(nf, {"m": "2026-12-21", "r": "2026-11-15", "x": "2026-12-01"})

    def test_cold_not_double_listed(self):
        c = [{"id": "a", "name": "A", "relationship": "recruiter", "status": "active", "log": [inn("2026-10-01")]}]
        r = report(c)
        self.assertEqual([x["id"] for x in r["cold"]], ["a"])
        self.assertEqual(r["overdue"], [])

    def test_due_window_and_today(self):
        c = [{"id": "a", "name": "A", "status": "active", "nextFollowUp": "2026-12-09", "log": [inn("2026-12-01")]},
             {"id": "b", "name": "B", "status": "active", "nextFollowUp": "2026-12-15", "log": [inn("2026-12-01")]},
             {"id": "c", "name": "C", "status": "active", "nextFollowUp": "2026-12-25", "log": [inn("2026-12-01")]}]
        r = report(c)
        self.assertEqual([(x["id"], x["inDays"]) for x in r["due"]], [("a", 0), ("b", 6)])
        self.assertIn({"id": "a", "why": "due-today"}, r["remind"])
        self.assertEqual(len(report(c, "2026-12-09", None, "--days", "20")["due"]), 3)

    def test_paused_and_archived_ignored(self):
        c = [{"id": "a", "name": "A", "status": "paused", "nextFollowUp": "2026-12-01"},
             {"id": "b", "name": "B", "status": "archived", "nextFollowUp": "2026-12-01"}]
        r = report(c)
        self.assertFalse(any(r[k] for k in ("overdue", "due", "nudge", "stop", "cold", "reachOut")))

    def test_duplicates(self):
        c = [{"id": "a", "name": "Priya Shah", "company": "Stripe"},
             {"id": "b", "name": "priya  shah", "company": "stripe"},
             {"id": "c", "name": "P. Shah", "email": "P@x.com"}, {"id": "d", "name": "Other", "email": "p@x.com"},
             {"id": "e", "name": "E", "linkedin": "https://www.linkedin.com/in/eee/"}, {"id": "f", "name": "F", "linkedin": "https://linkedin.com/in/eee"}]
        self.assertEqual(sorted(report(c)["duplicates"]), [["a", "b"], ["c", "d"], ["e", "f"]])

    def test_md_summary(self):
        text = run(SAMPLE, "--today", "2026-12-09", "--md")
        self.assertIn("**Nudge**", text)
        self.assertIn("Priya Shah (Stripe): no reply since Nov 27, nudge 1 of 2", text)
        self.assertIn("Tom Baker (TekSystems): 3 messages without a reply", text)
        empty = run(write([{"id": "a", "name": "A", "status": "active", "nextFollowUp": "2027-01-20", "log": [inn("2026-12-08")]}]), "--today", "2026-12-09", "--md")
        self.assertIn("Next: A on Jan 20", empty)


class Log(unittest.TestCase):
    def test_out_sets_waiting(self):
        f = write([{"id": "a", "name": "A", "relationship": "recruiter", "status": "active", "log": [inn("2026-11-01")]}])
        c = json.loads(run(f, "--log", "a", "--summary", "sent resume", "--today", "2026-12-09"))
        self.assertEqual((c["status"], c["nextFollowUp"], c["lastContact"]), ("waiting", "2026-12-16", "2026-12-09"))

    def test_in_uses_cadence_and_next_override(self):
        f = write([{"id": "a", "name": "A", "relationship": "hiring-manager", "status": "waiting", "log": [out("2026-12-01")]}])
        c = json.loads(run(f, "--log", "a", "--summary", "onsite", "--dir", "in", "--channel", "call", "--on", "2026-12-05", "--today", "2026-12-09"))
        self.assertEqual((c["status"], c["nextFollowUp"]), ("active", "2026-12-15"))
        c = json.loads(run(f, "--log", "a", "--summary", "x", "--dir", "in", "--next", "2027-01-05", "--today", "2026-12-09", "--write"))
        self.assertEqual(c["nextFollowUp"], "2027-01-05")
        saved = json.loads(Path(f).read_text())
        self.assertEqual(len(saved["contacts"][0]["log"]), 2)

    def test_unknown_id_fails(self):
        p = subprocess.run([sys.executable, "-I", str(SCRIPTS / "crm.py"), write([]), "--log", "zzz"], capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)


class Import(unittest.TestCase):
    def test_import_tracker_rows(self):
        f = write([{"id": "sam-rivera", "name": "Sam Rivera", "company": "Insight Global", "email": "sam.rivera@example.com", "status": "new", "jobs": []}])
        rows = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        json.dump({"rows": [
            {"company": "Insight Global", "title": "Data Engineer", "url": "https://x.example/1", "contactName": "Sam Rivera", "contactEmail": "SAM.RIVERA@example.com", "status": "Review"},
            {"company": "Robert Half", "title": "ETL Developer", "url": "https://x.example/2", "contactName": "Kim Park", "contactUrl": "https://www.linkedin.com/in/kim-park-x", "contactPhone": "555-0100"},
            {"company": "Robert Half", "title": "Data Analyst", "url": "https://x.example/3", "contactName": "Kim Park", "contactUrl": "https://www.linkedin.com/in/kim-park-x"},
            {"company": "Spam", "contactName": "Bot", "skipReason": "Spam / duplicate"},
            {"company": "NoContact", "title": "x"}]}, rows)
        rows.close()
        r = json.loads(run(f, "--import-tracker", rows.name, "--today", "2026-12-09", "--write"))
        self.assertEqual(r, {"added": ["kim-park"], "updated": ["kim-park", "sam-rivera"], "skipped": 2})
        saved = {c["id"]: c for c in json.loads(Path(f).read_text())["contacts"]}
        kim = saved["kim-park"]
        self.assertEqual((kim["relationship"], kim["status"], kim["phone"], len(kim["jobs"])), ("recruiter", "new", "555-0100", 2))
        self.assertEqual(len(saved["sam-rivera"]["jobs"]), 1)
        again = json.loads(run(f, "--import-tracker", rows.name, "--today", "2026-12-09"))
        self.assertEqual(again["added"], [])


class Calendar(unittest.TestCase):
    def test_ics(self):
        out_file = Path(tempfile.mkdtemp()) / "f.ics"
        run(SAMPLE, "--ics", out_file, "--today", "2026-12-09")
        text = out_file.read_bytes().decode()
        self.assertTrue(text.startswith("BEGIN:VCALENDAR\r\n"))
        self.assertEqual(text.count("BEGIN:VEVENT"), 6)
        self.assertIn("SUMMARY:Nudge Priya Shah (Stripe)", text)
        self.assertIn("SUMMARY:Reach out to Sam Rivera (Insight Global)", text)
        self.assertIn("DTSTART;VALUE=DATE:20261209", text)


class UpdateCheck(unittest.TestCase):
    def test_versions_agree(self):
        v = (ROOT / "networking-crm" / "VERSION").read_text().strip()
        self.assertIn(f"Version: {v} ", (ROOT / "networking-crm" / "SKILL.md").read_text())
        src = (SCRIPTS / "check_update.py").read_text()
        self.assertIn('REPO = "yaswanth8/networking-crm-skill"', src)

    def test_dashboard_defaults_match_script(self):
        import re
        html = (ROOT / "networking-crm" / "assets" / "networking-crm.html").read_text()
        js = re.search(r"const CADENCE = (\{[^}]+\})", html).group(1)
        js = json.loads(re.sub(r"'", '"', re.sub(r"(\b[a-z]+\b)(?=:)", r'"\1"', js)))
        sys.path.insert(0, str(SCRIPTS))
        import crm
        self.assertEqual(js, crm.CADENCE)



class NewInV11(unittest.TestCase):
    def test_owe_list_and_done(self):
        f = write([{"id": "a", "name": "Ana", "company": "Stripe", "relationship": "mentor", "status": "active", "log": [inn("2026-12-01")]}])
        c = json.loads(run(f, "--log", "a", "--summary", "coffee, she offered an intro", "--dir", "in", "--on", "2026-12-08",
                           "--owe", "send portfolio link", "--owe-by", "2026-12-10", "--today", "2026-12-09", "--write"))
        self.assertEqual((c["owe"][0]["what"], c["nextFollowUp"]), ("send portfolio link", "2026-12-10"))
        r = json.loads(run(f, "--today", "2026-12-11"))
        self.assertEqual((r["owe"][0]["late"], r["counts"]["owe"]), (True, 1))
        self.assertIn("**You owe**", run(f, "--today", "2026-12-11", "--md"))
        run(f, "--done", "a", "--write")
        self.assertEqual(json.loads(run(f, "--today", "2026-12-11"))["owe"], [])

    def test_who_at_ranks_people_at_company(self):
        f = write([{"id": "r", "name": "Rec", "company": "Other", "relationship": "recruiter",
                    "jobs": [{"company": "Stripe", "title": "DE"}], "log": [out("2026-12-01")]},
                   {"id": "m", "name": "Mo", "company": "Stripe, Inc.", "relationship": "colleague", "log": [inn("2026-11-20"), inn("2026-12-01")]},
                   {"id": "x", "name": "X", "company": "Datadog", "log": []}])
        r = json.loads(run(f, "--who-at", "stripe", "--today", "2026-12-09"))
        self.assertEqual([(x["id"], x["via"]) for x in r], [("m", "works there"), ("r", "job there")])

    def test_brief(self):
        f = write([{"id": "p", "name": "Priya Shah", "company": "Stripe", "title": "Recruiter", "relationship": "recruiter",
                    "howMet": "LinkedIn post", "log": [out("2026-11-20", "sent resume"), inn("2026-11-25", "she will send onsite dates")],
                    "owe": [{"what": "send references", "done": False}], "jobs": [{"company": "Stripe", "title": "Senior DE", "status": "Applied"}]}])
        b = run(f, "--brief", "p", "--today", "2026-12-09")
        for part in ("**Priya Shah**, Recruiter, Stripe", "Met: LinkedIn post", "They said: she will send onsite dates",
                     "You owe: send references", "Senior DE at Stripe"):
            self.assertIn(part, b)


class NewInV12(unittest.TestCase):
    def test_occasions_yearly_gift_order_by(self):
        c = [{"id": "priya", "name": "Priya", "status": "active", "log": [inn("2026-11-01")],
              "occasions": [{"what": "birthday", "date": "01-02", "gift": True, "budget": 50,
                             "given": [{"year": 2025, "gift": "book"}]},
                            {"what": "wedding", "date": "2026-06-01", "yearly": False}]}]
        rows = json.loads(run(write(c, {"giftLeadDays": 5}), "--occasions", "--today", "2026-12-20"))
        self.assertEqual([(r["what"], r["date"], r["orderBy"]) for r in rows], [("birthday", "2027-01-02", "2026-12-28")])
        self.assertEqual(rows[0]["lastGift"], "book")
        r = report(c, "2026-12-28", {"giftLeadDays": 5})
        self.assertIn({"id": "priya", "why": "occasion"}, r["remind"])
        ics = Path(tempfile.mkdtemp()) / "f.ics"
        run(write(c), "--ics", ics, "--today", "2026-12-20")
        self.assertIn("RRULE:FREQ=YEARLY", ics.read_text())

    def test_draft_auto_kinds(self):
        c = [{"id": "a", "name": "Ana Gomez", "email": "ana@example.com", "status": "waiting", "relationship": "recruiter",
              "jobs": [{"title": "Data Engineer", "company": "Stripe"}], "log": [out("2026-12-01", "Sent resume")]},
             {"id": "b", "name": "Bo Li", "status": "active", "relationship": "hiring-manager", "log": [inn("2026-12-09", "Onsite interview with the team")]},
             {"id": "c", "name": "Cy", "status": "waiting", "log": [out("2026-10-01"), out("2026-10-10"), out("2026-10-20")]},
             {"id": "d", "name": "Di", "status": "new", "company": "Acme", "relationship": "recruiter", "log": []}]
        f = write(c)
        a = json.loads(run(f, "--draft", "a", "--today", "2026-12-09"))
        self.assertEqual((a["kind"], a["subject"]), ("nudge", "Re: Data Engineer"))
        self.assertTrue(a["mailto"].startswith("mailto:ana%40example.com?subject="))
        self.assertIn("Dec 1", a["body"])
        self.assertEqual(json.loads(run(f, "--draft", "b", "--today", "2026-12-09"))["kind"], "thank-you")
        self.assertEqual(json.loads(run(f, "--draft", "c", "--today", "2026-12-09"))["kind"], "stop")
        self.assertEqual(json.loads(run(f, "--draft", "d", "--today", "2026-12-09"))["kind"], "intro")
        li = json.loads(run(f, "--draft", "a", "--channel", "linkedin", "--today", "2026-12-09"))
        self.assertIsNone(li["subject"])
        self.assertNotIn("\n", li["body"])


class ExportAndStats(unittest.TestCase):
    CSV = ("Notes:\n\"When exporting, some emails are missing\"\n\nFirst Name,Last Name,URL,Email Address,Company,Position,Connected On\n"
           "Ana,Lopez,https://www.linkedin.com/in/ana,,\"Stripe, Inc.\",Engineer,04 Dec 2023\n"
           "Priya,Shah,https://www.linkedin.com/in/priya,,Stripe,Recruiter,01 Jan 2024\n"
           "Bo,Li,https://www.linkedin.com/in/bo,,Pinstripe Labs,CEO,01 Jan 2024\n")

    def setUp(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
            f.write(self.CSV)
        self.csv = f.name
        self.file = write([{"id": "priya", "name": "Priya Shah", "company": "Stripe", "linkedin": "https://linkedin.com/in/priya", "log": []}])

    def test_search_stores_nothing(self):
        r = json.loads(run(self.file, "--connections", self.csv, "--who-at", "stripe", "--write"))
        self.assertEqual([x["name"] for x in r["linkedin"]], ["Ana Lopez"])
        self.assertEqual([x["id"] for x in r["saved"]], ["priya"])
        self.assertEqual(len(json.loads(Path(self.file).read_text())["contacts"]), 1)

    def test_add_is_paused_and_not_nagged(self):
        run(self.file, "--connections", self.csv, "--who-at", "stripe", "--add", "--write")
        ana = json.loads(Path(self.file).read_text())["contacts"][1]
        self.assertEqual((ana["status"], ana["howMet"]), ("paused", "LinkedIn connection on 2023-12-04"))
        rep = json.loads(run(self.file, "--today", "2026-12-20"))
        listed = json.dumps([rep[k] for k in ("overdue", "due", "reachOut", "nudge", "cold", "remind")])
        self.assertNotIn("ana-lopez", listed)

    def test_reply_rate(self):
        people = [{"name": "A", "relationship": "recruiter", "log": [out("2026-11-01"), inn("2026-11-04"), out("2026-12-19")]},
                  {"name": "B", "relationship": "recruiter", "log": [out("2026-11-01"), out("2026-11-10")]},
                  {"name": "C", "relationship": "mentor", "log": [out("2026-01-01")]}]
        s = json.loads(run(write(people), "--stats", "--today", "2026-12-20"))
        self.assertEqual((s["sent"], s["answered"], s["pending"], s["usualDaysToReply"]), (3, 1, 1, 3))
        self.assertIn("1 of 3 messages answered", run(write(people), "--stats", "--md", "--today", "2026-12-20"))


class Frontmatter(unittest.TestCase):
    def test_description_can_be_uploaded(self):
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "networking-crm", "SKILL.md"), encoding="utf-8") as f:
            desc = next(l for l in f if l.startswith("description: "))[len("description: "):].strip()
        self.assertLessEqual(len(desc), 1024)
        self.assertNotIn(": ", desc)  # an unquoted colon breaks the YAML header
        self.assertNotRegex(desc, "[<>]")


if __name__ == "__main__":
    unittest.main()
