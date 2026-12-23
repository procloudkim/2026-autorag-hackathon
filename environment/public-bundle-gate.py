"""Refuse a public deployment directory that carries local details, secrets or unexpected files.

Usage (from the repo root):
    .venv/bin/python -B environment/public-bundle-gate.py <assembled directory> \
        [--secrets-from FILE ...]

Every file of the directory is read. A finding names the file and the rule only; the matched text
is never printed, and values read from `--secrets-from` are compared in memory only.
Exit status: 0 clean (short JSON summary), 1 findings (JSON list), 2 the gate could not run.
The secret pattern and the per-file size limit are the publisher's own constants, evaluated from
`environment/release-publisher.py` so that the two checks cannot drift apart.
"""
import argparse
import ast
import functools
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import posixpath
import re
import sys

PUBLISHER_NAME = "release-publisher.py"
MAX_TOTAL = 8 * 1024 * 1024
MIN_SECRET_LENGTH = 12
INDEX_PAGE = "public/index.html"
REQUIRED_FILES = (INDEX_PAGE, "public/cases.js", "vercel.json", "package.json", "package-lock.json")
EXPECTED_FILE = re.compile(
    r"(?:public/(?:index\.html|favicon\.svg|cases\.js)"
    r"|public/assets/[^/]+\.(?:js|css|woff2)"
    r"|api/(?:[^/]+/)*[^/]+\.js"
    r"|lib/[^/]+\.mjs"
    r"|package\.json|package-lock\.json|vercel\.json|\.vercelignore)")
BLOB_TOKEN_VALUE = re.compile(rb"vercel_blob_rw_")
CONTENT_RULES = (
    ("loopback-host", re.compile(rb"localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\]", re.I)),
    ("local-port", re.compile(rb"(?<![A-Za-z0-9_.])(?:8600|18081)(?![A-Za-z0-9_])")),
    ("database-url", re.compile(rb"(?:bolt|neo4j)(?:\+[a-z]+)?://", re.I)),
    ("blob-token-value", BLOB_TOKEN_VALUE),
    ("blob-token-assignment", re.compile(rb"BLOB_READ_WRITE_TOKEN[\"'`]?\s*(?:=(?!=)|:)\s*[\"'`]?[A-Za-z0-9_$]")),
    ("local-path", re.compile(rb"/home/|/mnt/c/")),
    ("source-map-reference", re.compile(rb"sourceMappingURL")),
)
NOT_SAME_ORIGIN = re.compile(r"(?:[A-Za-z][A-Za-z0-9+.\-]*:|//|\\)")
QUOTED_VALUE = re.compile(rb"\"([^\"]+)\"|'([^']+)'")
WHITESPACE_RUN = re.compile(rb"\s{2,}")


class GateError(Exception):
    """The gate could not run; this is never a pass."""


def publisher_path():
    here = Path(__file__).resolve()
    for directory in (here.parent, *(parent / "environment" for parent in here.parents)):
        if (directory / PUBLISHER_NAME).is_file():
            return directory / PUBLISHER_NAME
    raise GateError(f"{PUBLISHER_NAME} was not found next to this script or in a parent checkout")


@functools.cache
def publisher_constant(name):
    """Evaluate one top-level constant of the publisher without importing (and running) the script."""
    path = publisher_path()
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return eval(compile(ast.Expression(node.value), str(path), "eval"), {"re": re})  # noqa: S307
    raise GateError(f"publisher constant not found: {name}")


def _collapse_whitespace(data):
    """One separator per whitespace run, a newline when the run had one.

    The publisher pattern anchors on a line start and then skips whitespace, which costs quadratic
    time on long blank runs (about 20 s for 40,000 blank lines). Collapsing keeps every match.
    """
    return WHITESPACE_RUN.sub(lambda run: b"\n" if b"\n" in run.group() else b" ", data)


def _secret_candidates(line):
    """The whole line, the value of KEY=VALUE, the password of user/password and any quoted string."""
    yield line
    body = line[len(b"export "):].lstrip() if line.startswith(b"export ") else line
    if b"=" in body:
        value = body.split(b"=", 1)[1].strip()
        yield value
        if len(value) >= 2 and value[:1] == value[-1:] and value[:1] in (b'"', b"'"):
            yield value[1:-1]
        elif value.split():
            yield value.split()[0]
    else:
        for separator in (b"/", b":"):
            if separator in body:
                yield body.split(separator, 1)[1].strip()
    for double, single in QUOTED_VALUE.findall(line):
        yield double or single


def load_secret_values(paths):
    """Values to look for, as bytes. A file that cannot be read or yields nothing stops the gate."""
    values = set()
    for path in paths:
        try:
            lines = Path(path).read_bytes().splitlines()
        except OSError:
            raise GateError(f"secrets file cannot be read: {path}") from None
        found = {candidate for line in lines if line.strip() for candidate in _secret_candidates(line.strip())
                 if len(candidate) >= MIN_SECRET_LENGTH}
        if not found:
            raise GateError(f"secrets file has no value of {MIN_SECRET_LENGTH} or more characters: {path}")
        values |= found
    return frozenset(values)


class _IndexAudit(HTMLParser):
    """Collects what the Content-Security-Policy of the deployment would block or what leaves the origin."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rules = set()
        self.local_references = []
        self._in_script = False

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name == "style":
                self.rules.add("index-style-attribute")
            if name in ("src", "href") and value is not None:
                reference = "".join(character for character in value if character > " ")
                if NOT_SAME_ORIGIN.match(reference):
                    self.rules.add("index-external-url")
                else:
                    self.local_references.append(reference)
        if tag == "style":
            self.rules.add("index-style-element")
        if tag == "script":
            self._in_script = True

    def handle_endtag(self, tag):
        if tag == "script":
            self._in_script = False

    def handle_data(self, data):
        if self._in_script and data.strip():
            self.rules.add("index-inline-script")


def _index_rules(data, present):
    audit = _IndexAudit()
    audit.feed(data.decode("utf-8", errors="replace"))
    audit.close()
    for reference in audit.local_references:
        path = reference.split("#", 1)[0].split("?", 1)[0]
        if path in ("", "/"):
            continue
        target = posixpath.normpath(posixpath.join("public", path.lstrip("/")))
        if not target.startswith("public/") or target not in present:
            audit.rules.add("index-missing-asset")
    return audit.rules


def _is_expected(relative):
    parts = relative.split("/")
    if "node_modules" in parts or any(".test." in part for part in parts):
        return False
    if any(part.startswith(".") for part in parts) and relative != ".vercelignore":
        return False
    return EXPECTED_FILE.fullmatch(relative) is not None


def _printable_path(relative, security, secret_values):
    """A file name can carry a secret too; such a path is not echoed."""
    raw = relative.encode("utf-8", errors="surrogateescape")
    if security.search(raw) or BLOB_TOKEN_VALUE.search(raw) or any(value in raw for value in secret_values):
        return "<redacted path>"
    return relative


def scan(directory, secret_values=()):
    """Return (findings, summary). Each finding is {"path", "rule"}; symlinks are reported, not followed."""
    directory = Path(directory)
    security = publisher_constant("SECURITY")
    max_file = publisher_constant("MAX_FILE")
    found, present, contents = set(), set(), {}
    total_bytes = 0

    for current, directory_names, file_names in os.walk(directory, followlinks=False):
        for name in sorted(directory_names + file_names):
            path = Path(current) / name
            relative = path.relative_to(directory).as_posix()
            shown = _printable_path(relative, security, secret_values)
            if path.is_symlink():
                found.add((shown, "symlink"))
                continue
            if path.is_dir():
                continue
            if not path.is_file():
                found.add((shown, "unexpected-file"))
                continue
            size = path.stat().st_size
            present.add(relative)
            total_bytes += size
            if not _is_expected(relative):
                found.add((shown, "unexpected-file"))
            if name.lower().endswith(".map"):
                found.add((shown, "source-map-file"))
            if size > max_file:
                found.add((shown, "file-too-large"))
                continue
            data = path.read_bytes()
            for rule, pattern in CONTENT_RULES:
                if pattern.search(data):
                    found.add((shown, rule))
            if security.search(_collapse_whitespace(data)):
                found.add((shown, "publisher-security-pattern"))
            if any(value in data for value in secret_values):
                found.add((shown, "listed-secret-value"))
            if relative == INDEX_PAGE:
                contents[relative] = data
        directory_names[:] = sorted(name for name in directory_names if not (Path(current) / name).is_symlink())

    if INDEX_PAGE in contents:
        found.update((INDEX_PAGE, rule) for rule in _index_rules(contents[INDEX_PAGE], present))
    found.update((name, "missing-required-file") for name in REQUIRED_FILES if name not in present)
    if total_bytes > MAX_TOTAL:
        found.add((".", "total-too-large"))

    findings = [{"path": path, "rule": rule} for path, rule in sorted(found)]
    return findings, {"files": len(present), "total_bytes": total_bytes}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("directory", type=Path, help="the assembled deployment directory")
    parser.add_argument("--secrets-from", action="extend", nargs="+", default=[], type=Path, metavar="FILE",
                        help="private file whose values must not appear in the directory; never printed")
    args = parser.parse_args(argv)
    try:
        if args.directory.is_symlink() or not args.directory.is_dir():
            raise GateError("the deployment directory does not exist or is not a real directory")
        secret_values = load_secret_values(args.secrets_from)
        findings, summary = scan(args.directory, secret_values)
        if not summary["files"]:
            raise GateError("the deployment directory has no files")
    except GateError as error:
        print(f"public-bundle-gate: {error}", file=sys.stderr)
        return 2
    if findings:
        print(json.dumps({"ok": False, **summary, "findings": findings}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps({"ok": True, **summary}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
