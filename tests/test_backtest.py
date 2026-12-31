"""Back-test: everyday cases the 1.3.0 release got wrong, plus the commands added in 1.4.0."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(os.environ.get("SKILL_ROOT") or Path(__file__).resolve().parent.parent)
SCRIPTS = ROOT / "networking-crm" / "scripts"


def run(script, *args, stdin=None, **files):
    """Run a script in a fresh folder holding `files` (name__ext=content); return its text."""
    with tempfile.TemporaryDirectory() as d:
        for name, content in files.items():
            text = content if isinstance(content, str) else json.dumps(content)
            (Path(d) / name.replace("__", ".")).write_text(text)
        r = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], cwd=d, input=stdin,
                           capture_output=True, text=True)
        out = r.stdout + "".join(p.read_text() for p in Path(d).glob("*.ics"))
        return out if r.returncode in (0, 1) and out else out + r.stderr


def data(*args, **kw):
    return json.loads(run(*args, **kw))


def c(name, company, **kw):
    return {"name": name, "company": company, "log": [], **kw}


BO = c("Bo Li", "Meta", relationship="recruiter", status="waiting",
       log=[{"date": "2026-12-01", "dir": "out", "summary": "intro sent"}],
       owe=[{"what": "send portfolio", "by": "2026-12-20", "done": False}, {"what": "intro to Sam", "by": "2027-01-05", "done": False}])


class Fixes(unittest.TestCase):
    def test_an_impossible_date_does_not_stop_everything(self):
        bad = c("Cy", "Q", status="active", log=[{"date": "2026-02-30", "dir": "in", "summary": "x"}])
        self.assertIn("Bo Li", run("crm.py", "c.json", "--today", "2026-12-28", "--md", c__json={"contacts": [BO, bad]}))

    def test_meta_is_not_metabase(self):
        out = run("crm.py", "c.json", "--who-at", "Meta", c__json={"contacts": [BO, c("Ana Ruiz", "Metabase")]})
        self.assertIn("Bo Li", out)
        self.assertNotIn("Ana", out)

    def test_two_people_with_one_name_stay_two_people(self):
        out = run("crm.py", "c.json", "--today", "2026-12-28", c__json={"contacts": [c("John Smith", "Acme"), c("John Smith", "Zeta")]})
        self.assertIn('"john-smith-2"', out)


class Features(unittest.TestCase):
    def test_top_is_short_and_says_why(self):
        out = run("crm.py", "c.json", "--top", 1, "--today", "2026-12-28", "--md", c__json={"contacts": [BO, c("Ana", "Q")]})
        self.assertIn("Bo Li", out)
        self.assertIn("portfolio", out)

    def test_done_closes_only_the_named_promise(self):
        r = data("crm.py", "c.json", "--done", "bo-li", "--what", "portfolio", c__json={"contacts": [BO]})
        owe = (r.get("contact") or r)["owe"]
        self.assertEqual([o["done"] for o in owe], [True, False])

    def test_merge_keeps_both_logs(self):
        a = c("Ana Ruiz", "Acme", id="ana", log=[{"date": "2026-12-01", "dir": "in", "summary": "coffee"}])
        b = c("Ana R.", "Acme", id="ana-r", email="ana@example.com", log=[{"date": "2026-12-05", "dir": "out", "summary": "thanks"}])
        r = data("crm.py", "c.json", "--merge", "ana", "ana-r", c__json={"contacts": [a, b]})
        self.assertEqual((r["delete"], len(r["contact"]["log"]), r["contact"]["email"]), ("ana-r", 2, "ana@example.com"))


if __name__ == "__main__":
    unittest.main()
