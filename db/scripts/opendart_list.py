"""Verify one catalog receipt against the official OpenDART filing list."""

import argparse
import http.client
import json
import os
import re
import ssl
import stat
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import urlencode

HOST = "opendart.fss.or.kr"
CORPORATION = "00141404"
FILING_DATE = "20230818"
RECEIPT = "20230818000424"
MAX_RESPONSE = 2 * 1024 * 1024


def read_key(home):
    """Open each component without following links, then validate the open file."""
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    uid = os.getuid()
    with ExitStack() as stack:
        def opendir(name, parent=None):
            fd = os.open(name, directory_flags, dir_fd=parent)
            stack.callback(os.close, fd)
            metadata = os.fstat(fd)
            if metadata.st_uid != uid or metadata.st_mode & 0o022:
                raise ValueError("Unsafe configuration directory")
            return fd

        home_fd = opendir(home)
        config_fd = opendir(".config", home_fd)
        private_fd = opendir("riskgraph", config_fd)
        if os.fstat(private_fd).st_mode & 0o077:
            raise ValueError("Unsafe private directory")
        fd = os.open("dart.key", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                     dir_fd=private_fd)
        stack.callback(os.close, fd)
        metadata = os.fstat(fd)
        if (metadata.st_uid != uid or not stat.S_ISREG(metadata.st_mode)
                or stat.S_IMODE(metadata.st_mode) not in (0o400, 0o600)
                or metadata.st_size > 64 or metadata.st_nlink != 1):
            raise ValueError("Unsafe credential file")
        value = os.read(fd, 65).rstrip(b"\r\n")
        if re.fullmatch(rb"[!-~]{40}", value) is None:
            raise ValueError("Invalid credential format")
        return value.decode("ascii")


def verify(home, connect=http.client.HTTPSConnection):
    """Return only public receipt fields. Never propagate request or response details."""
    result = dict(http_status=None, response_code=None, receipt_date=None, receipt_no=None)
    try:
        key = read_key(home)
        query = urlencode({"crtfc_key": key, "corp_code": CORPORATION,
                           "bgn_de": FILING_DATE, "end_de": FILING_DATE,
                           "page_no": "1", "page_count": "100"})
        connection = connect(HOST, timeout=15, context=ssl.create_default_context())
        try:
            connection.set_debuglevel(0)
            connection.request("GET", "/api/list.json?" + query,
                               headers={"Accept": "application/json"})
            response = connection.getresponse()
            result["http_status"] = response.status
            if response.status != 200:
                return result
            raw = response.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE:
                return result
            document = json.loads(raw)
        finally:
            connection.close()
        if not isinstance(document, dict):
            return result
        status = document.get("status")
        if not isinstance(status, str) or not re.fullmatch(r"[0-9]{3}", status):
            return result
        result["response_code"] = status
        rows = document.get("list")
        if status != "000" or not isinstance(rows, list):
            return result
        for row in rows:
            if (isinstance(row, dict) and row.get("corp_code") == CORPORATION
                    and row.get("rcept_dt") == FILING_DATE and row.get("rcept_no") == RECEIPT):
                result.update(receipt_date=row["rcept_dt"], receipt_no=row["rcept_no"])
                break
    except (OSError, ValueError, http.client.HTTPException, RecursionError):
        pass
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True,
                        help="send one authenticated GET for the catalog receipt")
    parser.parse_args()
    result = verify(Path.home())
    print(json.dumps(result, separators=(",", ":")))
    return 0 if result["receipt_no"] == RECEIPT else 1


if __name__ == "__main__":
    raise SystemExit(main())
