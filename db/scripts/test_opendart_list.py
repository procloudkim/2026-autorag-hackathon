"""Offline regressions for the single-request OpenDART verifier."""

import http.client
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import opendart_list as dart


@unittest.skipUnless(hasattr(os, "O_NOFOLLOW"), "requires POSIX file descriptors")
class OpenDartTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.private = self.home / ".config" / "riskgraph"
        self.private.mkdir(parents=True, mode=0o700)
        self.key = self.private / "dart.key"
        self.dummy = "s" * 40
        self.key.write_text(self.dummy + "\n")
        self.key.chmod(0o600)
        self.row = {"corp_code": dart.CORPORATION, "rcept_dt": dart.FILING_DATE,
                    "rcept_no": dart.RECEIPT, "report_nm": "private response text"}
        self.connect = Mock()
        self.connection = self.connect.return_value
        self.response = self.connection.getresponse.return_value

    def run_fake(self, status=200, data=None):
        self.response.status = status
        if data is None:
            data = {"status": "000", "list": [self.row]}
        self.response.read.return_value = data if isinstance(data, bytes) else json.dumps(data).encode()
        result = dart.verify(self.home, self.connect)
        self.assertEqual(set(result), {"http_status", "response_code", "receipt_date", "receipt_no"})
        self.assertNotIn(self.dummy, str(result))
        self.assertNotIn("private response text", str(result))
        return result

    def test_exact_receipt_with_one_pinned_https_get(self):
        result = self.run_fake()
        self.assertEqual(result, {"http_status": 200, "response_code": "000",
                                  "receipt_date": dart.FILING_DATE, "receipt_no": dart.RECEIPT})
        self.assertEqual(self.connect.call_args.args, ("opendart.fss.or.kr",))
        self.assertTrue(self.connect.call_args.kwargs["context"].check_hostname)
        self.connection.set_debuglevel.assert_called_once_with(0)
        self.connection.request.assert_called_once()
        verb, path = self.connection.request.call_args.args
        self.assertEqual((verb, urlsplit(path).path), ("GET", "/api/list.json"))
        self.assertEqual(parse_qs(urlsplit(path).query),
                         {"crtfc_key": [self.dummy], "corp_code": [dart.CORPORATION],
                          "bgn_de": [dart.FILING_DATE], "end_de": [dart.FILING_DATE],
                          "page_no": ["1"], "page_count": ["100"]})
        self.connection.close.assert_called_once()

    def test_redirect_and_http_error_are_never_followed(self):
        for status in [301, 302, 307, 308, 403, 429]:
            with self.subTest(status=status):
                self.connection.reset_mock()
                self.assertIsNone(self.run_fake(status)["receipt_no"])
                self.connection.request.assert_called_once()
                self.response.read.assert_not_called()

    def test_match_all_three_identity_fields(self):
        for field in self.row.keys() - {"report_nm"}:
            with self.subTest(field=field):
                self.assertIsNone(self.run_fake(data={"status": "000",
                                    "list": [dict(self.row, **{field: "wrong"})]})["receipt_no"])

    def test_failure_code_and_malformed_data(self):
        self.assertEqual(self.run_fake(data={"status": "013", "list": [self.row]})["response_code"], "013")
        for data in [b"bad", [], {"status": self.dummy}, {"status": "000", "list": None},
                     b" " * (dart.MAX_RESPONSE + 1)]:
            self.assertIsNone(self.run_fake(data=data)["receipt_no"])

    def test_insecure_permissions(self):
        for obj, mode in [(self.key, 0o644), (self.private, 0o755),
                          (self.private.parent, 0o777)]:
            with self.subTest(mode=mode):
                original = obj.stat().st_mode & 0o777
                obj.chmod(mode)
                try:
                    self.assertIsNone(self.run_fake()["http_status"])
                    self.connect.assert_not_called()
                finally:
                    obj.chmod(original)

    def test_reject_symlinks_and_hardlinked_file(self):
        for target in (self.key, self.private, self.private.parent):
            actual = target.with_name(target.name + "-real")
            target.rename(actual)
            target.symlink_to(actual)
            try:
                self.assertIsNone(self.run_fake()["http_status"])
                self.connect.assert_not_called()
            finally:
                target.unlink()
                actual.rename(target)
        os.link(self.key, self.home / "alias")
        self.assertIsNone(self.run_fake()["http_status"])
        self.connect.assert_not_called()

    def test_wrong_owner(self):
        with patch.object(dart.os, "getuid", return_value=os.getuid() + 1):
            self.assertIsNone(self.run_fake()["http_status"])
        self.connect.assert_not_called()

    def test_key_missing_or_invalid_no_connection(self):
        for value in [b"", b"x" * 39, b"x" * 41, bytes([255]) * 40, b"x" * 1000]:
            self.key.write_bytes(value)
            self.assertIsNone(self.run_fake()["http_status"])
        self.key.unlink()
        self.assertIsNone(self.run_fake()["http_status"])
        self.connect.assert_not_called()

    def test_request_exception_contains_no_secret_and_is_not_retried(self):
        self.connection.request.side_effect = http.client.HTTPException(self.dummy)
        self.assertIsNone(self.run_fake()["http_status"])
        self.connection.request.assert_called_once()
        self.connection.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
