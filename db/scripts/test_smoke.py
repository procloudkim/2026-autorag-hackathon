import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class SmokeCommandTest(unittest.TestCase):
    def test_neo4j_missing_credentials_fail_without_pass(self):
        with tempfile.TemporaryDirectory() as home:
            result = subprocess.run(
                [sys.executable, str(Path(__file__).with_name("smoke.py")), "neo4j"],
                env={**os.environ, "HOME": home},
                capture_output=True,
                text=True,
                timeout=5,
            )

        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr.strip(), "FAIL neo4j: credentials unavailable or invalid")
