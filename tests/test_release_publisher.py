import importlib.util
from pathlib import Path
import unittest

MODULE = Path(__file__).resolve().parents[1] / "environment/release-publisher.py"
spec = importlib.util.spec_from_file_location("publisher", MODULE)
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)


class ReleasePolicyTests(unittest.TestCase):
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

    def test_archive_paths_must_be_relative(self):
        for path in ("/etc/passwd", "../root.txt", "safe/../../file", "C:\\foo"):
            self.assertFalse(publisher.safe_path(path))
        self.assertTrue(publisher.safe_path("src/riskgraph/service.py"))
