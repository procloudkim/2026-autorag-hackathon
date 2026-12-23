import importlib.util
from pathlib import Path
import unittest

MODULE = Path(__file__).resolve().parents[1] / "environment/release-publisher.py"
spec = importlib.util.spec_from_file_location("publisher", MODULE)
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)


class ReleasePolicyTests(unittest.TestCase):
    def test_demo_requires_exact_approved_bytes_and_path(self):
        import hashlib
        from unittest.mock import patch

        movie = b"\x00\x00\x00\x18ftypisom" + b"fixture"
        page = b'<video><source src="media/riskgraph-demo.mp4"></video>'
        html_name, movie_name = "docs/index.html", "docs/media/riskgraph-demo.mp4"
        pins = {name: (len(blob), hashlib.sha256(blob).hexdigest())
                for name, blob in [(html_name, page), (movie_name, movie)]}
        with patch.object(publisher, "APPROVED_DEMO", {}):
            self.assertFalse(publisher.managed(html_name))
            self.assertFalse(publisher.managed(movie_name))
        with patch.object(publisher, "APPROVED_DEMO", pins):
            self.assertTrue(publisher.managed(movie_name))
            self.assertFalse(publisher.managed("docs/media/review.mp4"))
            publisher.validate_blob(movie_name, movie)
            publisher.validate_blob(html_name, page)
            for name, blob in [(movie_name, movie[:-1]), (html_name, page + b" "),
                               ("docs/media/review.mp4", movie), ("src/other.mp4", movie)]:
                with self.assertRaises(publisher.Hold):
                    publisher.validate_blob(name, blob)

    def test_demo_release_matches_reviewed_pair_and_local_video_source(self):
        from html.parser import HTMLParser

        class VideoSources(HTMLParser):
            def __init__(self):
                super().__init__()
                self.sources = []

            def handle_starttag(self, tag, attrs):
                if tag in {"source", "video"} and "src" in dict(attrs):
                    self.sources.append(dict(attrs)["src"])

        files = {publisher.DEMO_HTML, publisher.DEMO_MOVIE}
        if not publisher.APPROVED_DEMO:
            self.assertFalse(any((publisher.ROOT / path).exists() for path in files))
        else:
            self.assertEqual(set(publisher.APPROVED_DEMO), files)
            for path in publisher.APPROVED_DEMO:
                publisher.validate_blob(path, (publisher.ROOT / path).read_bytes())
            html = VideoSources()
            html.feed((publisher.ROOT / publisher.DEMO_HTML).read_text(encoding="utf-8"))
            self.assertTrue(html.sources)
            revision = publisher.APPROVED_DEMO[publisher.DEMO_MOVIE][1][:12]
            source = f"media/riskgraph-demo.mp4?v={revision}"
            self.assertTrue(all(src in {source, "./" + source} for src in html.sources))

    def test_deployment_publication_uses_reviewed_source_files_only(self):
        for path in ('.github/workflows/history-refresh.yml', 'environment/build-pages.py',
                     'deploy/history/data.json', 'deploy/history/history.test.mjs',
                     'deploy/README.md', 'deploy/vercel/public/index.html',
                     'deploy/vercel/lib/mailbox.mjs', 'deploy/wsl/riskgraph-public-worker.service.in',
                     'deploy/vercel/lib/v1.mjs', 'deploy/vercel/v1.test.mjs', 'deploy/vercel/api/v1/companies.js',
                     'deploy/vercel/api/v1/workspace.js', 'deploy/vercel/api/v1/screener.js',
                     'deploy/vercel/api/v1/cases.js', 'deploy/vercel/api/v1/ask.js',
                     'deploy/vercel/api/v1/result.js', 'deploy/wsl/public_ask.py', 'deploy/wsl/test_public_ask.py',
                     'deploy/dev/serve.mjs', 'deploy/dev/fs-mailbox.mjs'):
            self.assertTrue(publisher.managed(path), path)
        for path in ('.github/workflows/unreviewed.yml', 'deploy/history/private.json',
                     'deploy/vercel/.env.production', 'deploy/vercel/.vercel/project.json',
                     'deploy/vercel/node_modules/example/index.js', 'deploy/wsl/credentials.json',
                     'deploy/vercel/public/unreviewed.js', 'deploy/wsl/.scratch/run.json'):
            self.assertFalse(publisher.managed(path), path)

    def test_workflow_pins_equal_the_approved_demo_bytes(self):
        workflow = (publisher.ROOT / publisher.WORKFLOW).read_text(encoding="utf-8")
        for path in (publisher.DEMO_HTML, publisher.DEMO_MOVIE):
            size, digest = publisher.APPROVED_DEMO[path]
            self.assertIn(f"= {size}\n", workflow, path)
            self.assertEqual(workflow.count(digest), 2, path)

    def test_demo_first_screen_opens_the_pages_lookup(self):
        from html.parser import HTMLParser

        class Anchors(HTMLParser):
            def __init__(self):
                super().__init__()
                self.href, self.found = None, {}

            def handle_starttag(self, tag, attrs):
                self.href = dict(attrs).get("href") if tag == "a" else None

            def handle_data(self, data):
                if self.href and data.strip():
                    self.found[data.strip()] = self.href

        page = Anchors()
        page.feed((publisher.ROOT / publisher.DEMO_HTML).read_text(encoding="utf-8"))
        self.assertEqual(page.found.get("공시 이력 검색"), "history/")
        self.assertFalse(any("vercel.app" in url for url in page.found.values()))

    def test_filing_recipe_scopes_metadata_and_paths(self):
        for name in ("hydrate.py", "source-catalog.jsonl", "README.md"):
            self.assertTrue(publisher.managed("data/filing-recipe/" + name))
        for name in ("raw.html", "source.txt", "other.py", "secrets.json", "private/document.jsonl"):
            self.assertFalse(publisher.managed("data/filing-recipe/" + name))
        with self.assertRaises(publisher.Hold):
            publisher.validate_blob("data/filing-recipe/source-catalog.jsonl", b'{"body":"private raw filing"}\n')
        with self.assertRaises(publisher.Hold):
            publisher.validate_blob("data/filing-recipe/README.md", b"local /home/example/data")

    def test_visibility_pin_requires_named_repo_and_safe_merge_settings(self):
        import json
        import tempfile
        from unittest.mock import patch

        private = {"full_name": publisher.REPO, "visibility": "private", "delete_branch_on_merge": False}
        public = {**private, "visibility": "public"}
        with tempfile.TemporaryDirectory() as t, patch.object(publisher, "STATE", Path(t)):
            self.assertEqual(publisher.expected_visibility(), "private")
            publisher.verify_settings(private)
            for info in [public, {**private, "full_name": "other/project"}, {**private, "delete_branch_on_merge": True}]:
                with self.assertRaises(publisher.Hold):
                    publisher.verify_settings(info)
            pin = Path(t) / "publication.json"
            pin.write_text(json.dumps({"repo": publisher.REPO, "visibility": "public",
                                       "source_main": "a" * 40, "pages_commit": "b" * 40}))
            pin.chmod(0o600)
            publisher.verify_settings(public)
            with self.assertRaises(publisher.Hold):
                publisher.verify_settings(private)
            pin.chmod(0o644)
            with self.assertRaises(publisher.Hold):
                publisher.verify_settings(public)

    def test_public_mode_requires_confirmed_release_and_exact_pages_ref(self):
        import json
        import tempfile
        from unittest.mock import patch

        baseline, main, pages = "a" * 40, "b" * 40, "c" * 40
        settings = {"full_name": publisher.REPO, "visibility": "public", "delete_branch_on_merge": False}
        with tempfile.TemporaryDirectory() as t, patch.object(publisher, "STATE", Path(t)), \
                patch.object(publisher, "git"), patch.object(publisher, "remote_head", return_value=main), \
                patch.object(publisher, "wait_green", return_value=None) as gate, patch.object(publisher, "api") as api:
            (Path(t) / "state.json").write_text(json.dumps({"baseline": baseline}))
            (Path(t) / "demo-pages-candidate.json").write_text(
                json.dumps({"source_main": main, "branch": "codex/demo-pages", "candidate": pages}))
            pin = Path(t) / "publication.json"
            api.side_effect = lambda path: settings if not path else {"object": {"sha": pages}}
            with self.assertRaises(publisher.Hold):
                publisher.authorize_public(baseline)
            self.assertFalse(pin.exists())
            gate.return_value = 123
            api.side_effect = lambda path: settings if not path else {"object": {"sha": baseline}}
            with self.assertRaises(publisher.Hold):
                publisher.authorize_public(baseline)
            self.assertFalse(pin.exists())
            api.side_effect = lambda path: settings if not path else {"object": {"sha": pages}}
            publisher.authorize_public(baseline)
            self.assertEqual(json.loads(pin.read_text())["pages_commit"], pages)

    def test_standby_runs_one_locked_cycle_only_for_inactive_unit(self):
        from unittest.mock import patch
        from subprocess import CompletedProcess

        with patch.object(publisher, "stop_reason", return_value=None), patch.object(publisher.subprocess, "run") as run:
            run.return_value = CompletedProcess([], 0, stdout="active\n")
            self.assertEqual(publisher.standby_tick("a"*40), "primary-active")
            self.assertEqual(run.call_count, 1)
            run.reset_mock()
            run.side_effect = [CompletedProcess([], 0, stdout="inactive\n"), CompletedProcess([], 0)]
            self.assertEqual(publisher.standby_tick("a"*40), "recovery-cycle")
            self.assertIn("--once", run.call_args.args[0])
        with patch.object(publisher, "stop_reason", return_value="manual pause"), patch.object(publisher.subprocess, "run") as run:
            self.assertEqual(publisher.standby_tick("a"*40), "stop: manual pause")
            run.assert_not_called()

    def test_shared_stop_controls_submission_receipt_and_manual_pause(self):
        import tempfile
        import json
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as t, patch.object(publisher, "STATE", Path(t)), \
                patch.object(publisher, "OPS", Path(t)), patch.object(publisher, "DEADLINE", publisher.dt.datetime.max.replace(tzinfo=publisher.dt.timezone.utc)):
            self.assertIsNone(publisher.stop_reason())
            (Path(t) / "PAUSE").touch()
            self.assertEqual(publisher.stop_reason(), "manual pause")
            (Path(t) / "PAUSE").rename(Path(t) / "pause-test-finished")
            (Path(t) / "STATUS.json").write_text("{")
            with self.assertRaises(publisher.Hold):
                publisher.stop_reason()
            (Path(t) / "STATUS.json").write_text(json.dumps({"submission": {"confirmed": True}}))
            self.assertEqual(publisher.stop_reason(), "confirmed submission")
            (Path(t) / "logs").mkdir()
            (Path(t) / "logs/submission.verified").touch()
            self.assertEqual(publisher.stop_reason(), "verified receipt")

    def test_candidate_scope(self):
        self.assertTrue(publisher.managed("src/riskgraph/api.py"))
        self.assertTrue(publisher.managed("tests/test_retrieval.py"))
        for path in (".env", "corpus/raw.txt", ".aws/config", "src/private.key", "src/.env.dev",
                     "tests/__pycache__/x.pyc", "records/control/log.json", "../src/app.py"):
            self.assertFalse(publisher.managed(path), path)

    def test_staged_secret_and_binary(self):
        for content in (b"prefix " + b"gh" + b"p_" + b"a" * 35,
                        b"-----BEGIN " + b"PRIVATE KEY-----", b"a\x00b",
                        b'api_key = "' + b"secretfixture123456789" + b'"'):
            with self.assertRaises(publisher.Hold):
                publisher.validate_blob("src/app.py", content)
        publisher.validate_blob("src/app.py", b'api_key = os.environ["QWEN_API_KEY"]\n')

    def test_only_additions_and_modifications(self):
        publisher.validate_status([("A", "src/a.py"), ("M", "src/b.py")])
        for status in ("D", "R098", "C100", "T", "U"):
            with self.assertRaises(publisher.Hold):
                publisher.validate_status([(status, "src/a.py")])

    def test_selects_only_verified_exact_workflow_commit(self):
        sha = "1" * 40
        run = dict(id=17, path=".github/workflows/riskgraph.yml", event="pull_request",
                   head_sha=sha, status="completed", conclusion="success",
                   head_repository={"full_name": publisher.REPO})
        self.assertEqual(publisher.match_run([run], sha, "pull_request")["id"], 17)
        for field, value in (("head_sha", "2" * 40), ("event", "push"), ("path", "other.yml"),
                             ("head_repository", {"full_name": "a/fork"})):
            self.assertIsNone(publisher.match_run([{**run, field: value}], sha, "pull_request"))

    def test_snapshot_keeps_the_live_index_and_rejects_deleted_tracked_files(self):
        import subprocess
        import tempfile
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "workspace"
            state = Path(temp) / "publisher-state"
            root.mkdir()
            state.mkdir()
            subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root, check=True)
            readme = root / "README.md"
            readme.write_text("initial\n")
            subprocess.run(["git", "add", "README.md"], cwd=root, check=True)
            subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                            "commit", "-qm", "initial"], cwd=root, check=True)
            base = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root).decode().strip()
            original_cmd = publisher.cmd

            def run_local(args, **kwargs):
                kwargs.setdefault("cwd", root)
                return original_cmd(args, **kwargs)

            with patch.object(publisher, "ROOT", root), patch.object(publisher, "STATE", state), \
                    patch.object(publisher, "cmd", run_local):
                readme.write_text("source update\n")
                _, first_paths, seen = publisher.snapshot(base, base, {})
                self.assertEqual(first_paths, [])
                _, paths, _ = publisher.snapshot(base, base, seen)
                self.assertEqual(paths, ["README.md"])
                self.assertEqual(publisher.git("diff", "--cached", "--name-only"), b"")
                readme.rename(root / "moved.md")
                with self.assertRaisesRegex(publisher.Hold, "removed or renamed"):
                    publisher.snapshot(base, base)

    def test_archive_paths_must_be_relative(self):
        for path in ("/etc/passwd", "../root.txt", "safe/../../file", "C:\\foo"):
            self.assertFalse(publisher.safe_path(path))
        self.assertTrue(publisher.safe_path("src/riskgraph/service.py"))
