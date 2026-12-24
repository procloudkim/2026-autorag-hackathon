"""Contract for the exact files served from the project subdirectory on Pages."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FILES = {"index.html", "media/riskgraph-demo.mp4",
         "history/index.html", "history/style.css", "history/app.js",
         "history/history.mjs", "history/comparison.svg", "history/data.json"}


class PagesTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)
        self.site = self.folder / "site"

    def build(self, *args):
        return subprocess.run([sys.executable, "-B", "environment/build-pages.py", str(self.site), *args],
                              cwd=ROOT, text=True, capture_output=True)

    def test_daily_refresh_deploys_the_lookup_first_then_publishes_the_same_data_on_pages(self):
        workflows = ROOT / ".github/workflows"
        refresh = (workflows / "history-refresh.yml").read_text()
        order = ["db/scripts/history_refresh.py", "deploy deploy/history --prod",
                 "git checkout -- deploy/history/data.json", "environment/build-pages.py", "--history",
                 "actions/upload-pages-artifact@v5", "needs: refresh", "github-pages", "actions/deploy-pages@v5"]
        self.assertEqual([step for step in order if step not in refresh], [])
        self.assertEqual(sorted(order, key=refresh.index), order)
        refresh_job, pages_job = refresh.split("\n  pages:\n")
        for permission in ("pages: write", "id-token: write"):
            self.assertNotIn(permission, refresh_job)
            self.assertIn(permission, pages_job)
        self.assertIn("environment/build-pages.py", (workflows / "riskgraph.yml").read_text())

    def test_the_history_page_works_from_both_addresses(self):
        page = (ROOT / "deploy/history/index.html").read_text()
        script = (ROOT / "deploy/history/app.js").read_text()
        self.assertIn('property="og:url" content="https://riskgraph-history.vercel.app/"', page)
        self.assertIn("https://procloudkim.github.io/2026-autorag-hackathon/", script)  # the cases exist only there
        self.assertNotIn("../?case=", script)
        self.assertIn("하루에 한 번", script)

    def test_only_public_files_are_copied_and_previous_output_cannot_be_mixed_in(self):
        result = self.build()
        self.assertEqual(result.returncode, 0, result.stderr)
        paths = {p.relative_to(self.site).as_posix() for p in self.site.rglob("*") if p.is_file()}
        self.assertEqual(paths, FILES)
        self.assertEqual((self.site/"history/data.json").read_bytes(), (ROOT/"deploy/history/data.json").read_bytes())
        (self.site/"unreviewed.txt").write_text("fixture")
        self.assertNotEqual(self.build().returncode, 0)

    def test_refresh_cannot_publish_regression_or_unreviewed_fields(self):
        source = ROOT / "deploy/history/data.json"
        data = json.loads(source.read_text())
        company = next(c for c in data["companies"] if c["events"])
        event = company["events"].pop()
        snapshot = self.folder / "refresh.json"
        def attempt():
            snapshot.write_text(json.dumps(data, ensure_ascii=False))
            return self.build("--history", snapshot)
        self.assertNotEqual(attempt().returncode, 0)
        company["events"].append(event)
        company["private"] = "not-for-publication"
        refused = attempt()
        self.assertNotEqual(refused.returncode, 0)
        self.assertNotIn("not-for-publication", refused.stderr)
        self.assertFalse(self.site.exists())
        del company["private"]
        result = attempt()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_former_name_is_published_only_as_a_name_and_a_day_the_file_covers(self):
        data = json.loads((ROOT / "deploy/history/data.json").read_text())
        company, snapshot = data["companies"][0], self.folder / "refresh.json"
        for old in ([], "옛이름", [["옛이름"]], [["옛이름", "2020-03-27", "20200327900001"]], [["", "2020-03-27"]], [["옛이름", "2020-02-30"]],
                    [["옛이름", "2018-12-31"]], [[company["name"], "2020-03-27"]]):
            company["old"] = old
            snapshot.write_text(json.dumps(data, ensure_ascii=False))
            self.assertNotEqual(self.build("--history", snapshot).returncode, 0, old)
        company["old"] = [["옛이름", "2020-03-27"], ["더옛이름", "2019-03-29"]]
        snapshot.write_text(json.dumps(data, ensure_ascii=False))
        result = self.build("--history", snapshot)
        self.assertEqual(result.returncode, 0, result.stderr)
