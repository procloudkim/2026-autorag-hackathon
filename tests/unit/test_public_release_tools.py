"""Release tools for the public app: the deployment assembler and the bundle gate.

Forbidden fixtures are joined at run time on purpose. A literal that matches the publisher's
SECURITY pattern inside this file would block every publication of the repository.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import time

import pytest

HERE = Path(__file__).resolve()
TOOLS = HERE.parents[2] / "environment"


def load_tool(file_name):
    spec = importlib.util.spec_from_file_location(file_name.replace("-", "_").removesuffix(".py"), TOOLS / file_name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


assembler = load_tool("assemble-public-app.py")
gate = load_tool("public-bundle-gate.py")

MIB = 1024 * 1024
PUBLISHER_KEY = "s" + "k-" + "Z9" * 14
BLOB_TOKEN = "vercel" + "_blob_" + "rw_" + "Ab12" * 6
LISTED_SECRET = "worker" + "-private-" + "value-0123456789"
LOOPBACK_NAME = "local" + "host"
LOOPBACK_V4 = ".".join(["127", "0", "0", "1"])
ANY_V4 = ".".join(["0"] * 4)
LOOPBACK_V6 = "[" + "::1" + "]"
HOME_PATH = "/" + "home" + "/someone/project"
WINDOWS_MOUNT = "/" + "mnt" + "/c/Users/someone"
TOKEN_ASSIGNMENT = "BLOB_READ_" + "WRITE_TOKEN" + "='placeholder'"
MAP_COMMENT = "//# source" + "MappingURL=index-a1b2c3.js.map"

GOOD_INDEX = """<!doctype html>
<html lang="ko">
  <head>
    <meta charset="UTF-8" />
    <link rel="icon" type="image/svg+xml" href="/favicon.svg" />
    <title>RiskGraph</title>
    <script type="module" crossorigin src="/assets/index-a1b2c3.js"></script>
    <link rel="stylesheet" crossorigin href="/assets/index-d4e5f6.css">
  </head>
  <body>
    <div id="root"></div>
  </body>
</html>
"""


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


def make_frontend_dist(root):
    write(root / "index.html", GOOD_INDEX)
    write(root / "favicon.svg", '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"></svg>\n')
    write(root / "assets/index-a1b2c3.js", "const app = 86001 + 118081;\nexport default app;\n")
    write(root / "assets/index-d4e5f6.css", "body{margin:0}\n")
    write(root / "assets/pretendard-subset.woff2", b"wOF2\x00\x01\x00\x00binary")
    return root


def make_vercel_project(root):
    write(root / "api/analysis.js", "export default function handler() {}\n")
    write(root / "api/v1/ask.js", "export {ask as default} from '../../lib/v1.mjs';\n")
    write(root / "lib/v1.mjs", "export const SCHEMA = 'v2';\nexport function ask() {}\n")
    write(root / "lib/mailbox.mjs", "export function read() {}\n")
    write(root / "lib/v1.test.mjs", "import test from 'node:test';\n")
    write(root / "lib/.env.production", "PLACEHOLDER=1\n")
    write(root / "v1.test.mjs", "import test from 'node:test';\n")
    write(root / "request.test.mjs", "import test from 'node:test';\n")
    write(root / "node_modules/@vercel/blob/index.js", "export {};\n")
    write(root / "api/node_modules/nested/index.js", "export {};\n")
    write(root / ".vercel/project.json", "{}\n")
    write(root / "api/.vercel/project.json", "{}\n")
    write(root / ".env.local", "PLACEHOLDER=1\n")
    write(root / "public/index.html", "<!doctype html><title>old form</title>\n")
    write(root / "public/app.js", "// old form\n")
    write(root / "public/style.css", "/* old form */\n")
    write(root / "public/cases.js", "export const cases = [];\n")
    write(root / "package.json", '{"name":"riskgraph-live","private":true,"type":"module"}\n')
    write(root / "package-lock.json", '{"name":"riskgraph-live","lockfileVersion":3}\n')
    write(root / "vercel.json", '{"framework":null,"outputDirectory":"public"}\n')
    write(root / ".vercelignore", ".env*\nnode_modules/\n*.test.mjs\n")
    return root


EXPECTED_DEPLOYMENT = {
    ".vercelignore", "package.json", "package-lock.json", "vercel.json",
    "api/analysis.js", "api/v1/ask.js", "lib/mailbox.mjs", "lib/v1.mjs",
    "public/index.html", "public/favicon.svg", "public/cases.js",
    "public/assets/index-a1b2c3.js", "public/assets/index-d4e5f6.css", "public/assets/pretendard-subset.woff2",
}


@pytest.fixture
def sources(tmp_path):
    return make_frontend_dist(tmp_path / "dist"), make_vercel_project(tmp_path / "vercel")


@pytest.fixture
def bundle(tmp_path, sources):
    out = tmp_path / "out"
    assembler.assemble(*sources, out)
    return out


def files_under(root):
    return {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()}


# --- assembler -----------------------------------------------------------------------------


def test_plan_lists_exactly_the_deployment_files(sources):
    plan = assembler.plan_copies(*sources)

    assert {destination for _, destination in plan} == EXPECTED_DEPLOYMENT
    assert [destination for _, destination in plan] == sorted(destination for _, destination in plan)


def test_plan_takes_the_page_from_the_frontend_and_cases_from_the_vercel_project(sources):
    frontend_dist, vercel = sources
    plan = {destination: source for source, destination in assembler.plan_copies(frontend_dist, vercel)}

    assert plan["public/index.html"] == frontend_dist / "index.html"
    assert plan["public/cases.js"] == vercel / "public/cases.js"
    assert "public/app.js" not in plan and "public/style.css" not in plan


@pytest.mark.parametrize("excluded", [
    "node_modules", ".vercel", ".env.local", ".env.production", "v1.test.mjs", "request.test.mjs", "project.json",
])
def test_plan_never_contains_local_or_test_files(sources, excluded):
    destinations = [destination for _, destination in assembler.plan_copies(*sources)]

    assert not [destination for destination in destinations if excluded in destination.split("/")]


def test_plan_is_pure(sources, tmp_path):
    before = files_under(tmp_path)

    assembler.plan_copies(*sources)

    assert files_under(tmp_path) == before


@pytest.mark.parametrize("missing", [
    "dist/index.html", "vercel/public/cases.js", "vercel/vercel.json", "vercel/package.json",
    "vercel/package-lock.json", "vercel/.vercelignore",
])
def test_plan_refuses_incomplete_sources(sources, tmp_path, missing):
    (tmp_path / missing).unlink()

    with pytest.raises(assembler.AssemblyError):
        assembler.plan_copies(*sources)


def test_plan_refuses_a_frontend_without_assets(sources, tmp_path):
    for path in (tmp_path / "dist/assets").iterdir():
        path.unlink()

    with pytest.raises(assembler.AssemblyError):
        assembler.plan_copies(*sources)


@pytest.mark.parametrize("link, target", [
    ("vercel/api/linked.js", "vercel/lib/v1.mjs"),
    ("vercel/lib/linked", "vercel/api"),
    ("dist/assets/linked.js", "dist/index.html"),
    ("dist/favicon.svg", "vercel/vercel.json"),
])
def test_plan_refuses_symlinks(sources, tmp_path, link, target):
    link_path = tmp_path / link
    link_path.unlink(missing_ok=True)
    link_path.symlink_to(tmp_path / target)

    with pytest.raises(assembler.AssemblyError, match="symlink"):
        assembler.plan_copies(*sources)


def test_assemble_writes_the_planned_files_and_nothing_else(sources, tmp_path):
    out = tmp_path / "out"

    manifest = assembler.assemble(*sources, out)

    assert files_under(out) == EXPECTED_DEPLOYMENT
    assert (out / "public/index.html").read_text(encoding="utf-8") == GOOD_INDEX
    assert [entry["path"] for entry in manifest] == sorted(EXPECTED_DEPLOYMENT)
    for entry in manifest:
        data = (out / entry["path"]).read_bytes()
        assert entry == {"path": entry["path"], "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def test_assemble_accepts_an_existing_empty_directory(sources, tmp_path):
    out = tmp_path / "out"
    out.mkdir()

    assembler.assemble(*sources, out)

    assert files_under(out) == EXPECTED_DEPLOYMENT


def test_assemble_refuses_a_non_empty_output(sources, tmp_path):
    out = tmp_path / "out"
    write(out / "keep.txt", "previous deployment\n")

    with pytest.raises(assembler.AssemblyError, match="empty"):
        assembler.assemble(*sources, out)

    assert files_under(out) == {"keep.txt"}


def test_assemble_refuses_an_output_inside_a_source(sources):
    frontend_dist, vercel = sources

    with pytest.raises(assembler.AssemblyError):
        assembler.assemble(frontend_dist, vercel, vercel / "api" / "out")

    assert not (vercel / "api" / "out").exists()


def test_assemble_refuses_a_symlinked_output(sources, tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    out = tmp_path / "out"
    out.symlink_to(real)

    with pytest.raises(assembler.AssemblyError, match="symlink"):
        assembler.assemble(*sources, out)

    assert not files_under(real)


def test_assemble_writes_nothing_when_the_plan_fails(sources, tmp_path):
    (tmp_path / "vercel/public/cases.js").unlink()
    out = tmp_path / "out"

    with pytest.raises(assembler.AssemblyError):
        assembler.assemble(*sources, out)

    assert not out.exists()


def test_assembler_cli_prints_the_manifest_as_json(sources, tmp_path, capsys):
    frontend_dist, vercel = sources
    out = tmp_path / "out"

    code = assembler.main(["--frontend-dist", str(frontend_dist), "--vercel", str(vercel), "--out", str(out)])

    printed = json.loads(capsys.readouterr().out)
    assert code == 0
    assert {entry["path"] for entry in printed["files"]} == EXPECTED_DEPLOYMENT
    assert printed["file_count"] == len(EXPECTED_DEPLOYMENT)
    assert printed["total_bytes"] == sum(entry["size"] for entry in printed["files"])
    assert all(set(entry) == {"path", "size", "sha256"} for entry in printed["files"])


def test_assembler_cli_reports_a_refusal_without_a_traceback(sources, tmp_path, capsys):
    frontend_dist, vercel = sources
    out = tmp_path / "out"
    write(out / "keep.txt", "previous deployment\n")

    code = assembler.main(["--frontend-dist", str(frontend_dist), "--vercel", str(vercel), "--out", str(out)])

    captured = capsys.readouterr()
    assert code != 0
    assert captured.out == ""
    assert "empty" in captured.err and "Traceback" not in captured.err


# --- gate ----------------------------------------------------------------------------------


def rules(findings):
    return {finding["rule"] for finding in findings}


def append(path, text):
    with path.open("a", encoding="utf-8") as stream:
        stream.write(text)


def test_gate_passes_an_assembled_deployment(bundle):
    findings, summary = gate.scan(bundle)

    assert findings == []
    assert summary == {
        "files": len(EXPECTED_DEPLOYMENT),
        "total_bytes": sum(path.stat().st_size for path in bundle.rglob("*") if path.is_file()),
    }


def test_gate_cli_prints_a_short_summary_on_success(bundle, capsys):
    code = gate.main([str(bundle)])

    printed = json.loads(capsys.readouterr().out)
    assert code == 0
    assert printed["ok"] is True
    assert printed["files"] == len(EXPECTED_DEPLOYMENT)
    assert printed["total_bytes"] > 0


CONTENT_CASES = [
    ("loopback-host", "public/assets/index-a1b2c3.js", "fetch('http://" + LOOPBACK_NAME + "/api');\n"),
    ("loopback-host", "lib/v1.mjs", "const base = 'http://" + LOOPBACK_V4 + "';\n"),
    ("loopback-host", "api/v1/ask.js", "const bind = '" + ANY_V4 + "';\n"),
    ("loopback-host", "public/cases.js", "const base = 'http://" + LOOPBACK_V6 + "';\n"),
    ("local-port", "public/assets/index-a1b2c3.js", "const port = " + str(8000 + 600) + ";\n"),
    ("local-port", "lib/v1.mjs", "const base = 'http://internal:" + str(18000 + 81) + "/ready';\n"),
    ("database-url", "lib/v1.mjs", "const graph = '" + "bolt" + "://graph';\n"),
    ("database-url", "api/analysis.js", "const graph = '" + "neo4j" + "://graph';\n"),
    ("blob-token-value", "public/assets/index-a1b2c3.js", "const token = '" + BLOB_TOKEN + "';\n"),
    ("blob-token-assignment", "vercel.json", "\n" + TOKEN_ASSIGNMENT + "\n"),
    ("blob-token-assignment", "lib/mailbox.mjs", 'const env = {"BLOB_READ_' + 'WRITE_TOKEN": "placeholder"};\n'),
    ("local-path", "public/assets/index-a1b2c3.js", "// built in " + HOME_PATH + "\n"),
    ("local-path", "package-lock.json", "\n" + WINDOWS_MOUNT + "\n"),
    ("source-map-reference", "public/assets/index-a1b2c3.js", MAP_COMMENT + "\n"),
    ("publisher-security-pattern", "public/assets/index-a1b2c3.js", "const key = '" + PUBLISHER_KEY + "';\n"),
]


@pytest.mark.parametrize("rule, name, addition", CONTENT_CASES)
def test_gate_reports_forbidden_content(bundle, rule, name, addition):
    append(bundle / name, addition)

    findings, _ = gate.scan(bundle)

    assert {"path": name, "rule": rule} in findings
    assert all(set(finding) == {"path", "rule"} for finding in findings)


@pytest.mark.parametrize("harmless", [
    "const total = 86001;\n", "const ratio = 0.18081e3 + x8600;\n", "const id = 'a8600b';\n",
    "if (process.env.BLOB_READ_" + "WRITE_TOKEN === undefined) throw new Error('unavailable');\n",
    "const home = '/homepage/';\n",
])
def test_gate_accepts_look_alike_content(bundle, harmless):
    append(bundle / "lib/v1.mjs", harmless)

    assert gate.scan(bundle)[0] == []


def test_gate_never_prints_a_publisher_pattern_match(bundle, capsys):
    append(bundle / "lib/v1.mjs", "const key = '" + PUBLISHER_KEY + "';\n")

    code = gate.main([str(bundle)])

    captured = capsys.readouterr()
    printed = json.loads(captured.out)
    assert code == 1
    assert printed["ok"] is False
    assert {"path": "lib/v1.mjs", "rule": "publisher-security-pattern"} in printed["findings"]
    assert PUBLISHER_KEY not in captured.out + captured.err
    assert PUBLISHER_KEY[:12] not in captured.out + captured.err


@pytest.mark.parametrize("line", [
    LISTED_SECRET,
    "WORKER_VALUE=" + LISTED_SECRET,
    "export WORKER_VALUE='" + LISTED_SECRET + "'",
    'WORKER_VALUE="' + LISTED_SECRET + '"',
    '  "worker_value": "' + LISTED_SECRET + '",',
])
def test_gate_reports_a_listed_secret_without_printing_it(bundle, tmp_path, capsys, line):
    secrets = write(tmp_path / "private" / "worker.env", "# comment\n\nSHORT=abc\n" + line + "\n")
    append(bundle / "public/assets/index-a1b2c3.js", "const leaked = '" + LISTED_SECRET + "';\n")

    code = gate.main([str(bundle), "--secrets-from", str(secrets)])

    captured = capsys.readouterr()
    assert code == 1
    assert {"path": "public/assets/index-a1b2c3.js", "rule": "listed-secret-value"} in json.loads(captured.out)["findings"]
    assert LISTED_SECRET not in captured.out + captured.err
    assert LISTED_SECRET[:12] not in captured.out + captured.err


@pytest.mark.parametrize("line", ["graph/" + LISTED_SECRET, "graph:" + LISTED_SECRET])
def test_gate_compares_the_password_of_a_user_and_password_line(bundle, tmp_path, line):
    secrets = write(tmp_path / "private" / "graph-auth", line + "\n")
    append(bundle / "lib/v1.mjs", "const leaked = '" + LISTED_SECRET + "';\n")

    findings, _ = gate.scan(bundle, gate.load_secret_values([secrets]))

    assert findings == [{"path": "lib/v1.mjs", "rule": "listed-secret-value"}]


def test_gate_reads_every_secrets_file(bundle, tmp_path):
    first = write(tmp_path / "private" / "first.env", "FIRST=unrelated-value-000000\n")
    second = write(tmp_path / "private" / "second.env", "SECOND=" + LISTED_SECRET + "\n")
    append(bundle / "api/analysis.js", "// " + LISTED_SECRET + "\n")

    values = gate.load_secret_values([first, second])
    findings, _ = gate.scan(bundle, values)

    assert {"path": "api/analysis.js", "rule": "listed-secret-value"} in findings


def test_gate_ignores_secret_values_shorter_than_twelve_characters(bundle, tmp_path):
    secrets = write(tmp_path / "private" / "worker.env", "MODE=margin\nLONG=" + LISTED_SECRET + "\n")

    values = gate.load_secret_values([secrets])

    assert b"margin" not in values and LISTED_SECRET.encode() in values
    assert gate.scan(bundle, values)[0] == []


def test_gate_passes_with_secrets_that_do_not_appear(bundle, tmp_path, capsys):
    secrets = write(tmp_path / "private" / "worker.env", "WORKER_VALUE=" + LISTED_SECRET + "\n")

    assert gate.main([str(bundle), "--secrets-from", str(secrets)]) == 0
    assert LISTED_SECRET not in capsys.readouterr().out


@pytest.mark.parametrize("content", [None, "", "A=b\nshort\n"])
def test_gate_fails_closed_when_a_secrets_file_gives_nothing_to_compare(bundle, tmp_path, capsys, content):
    secrets = tmp_path / "private" / "worker.env"
    if content is not None:
        write(secrets, content)

    code = gate.main([str(bundle), "--secrets-from", str(secrets)])

    captured = capsys.readouterr()
    assert code == 2
    assert captured.out == ""
    assert "worker.env" in captured.err and "Traceback" not in captured.err


def test_gate_fails_closed_on_a_missing_or_empty_directory(tmp_path, capsys):
    empty = tmp_path / "empty"
    empty.mkdir()

    assert gate.main([str(tmp_path / "absent")]) == 2
    assert gate.main([str(empty)]) == 2
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("name", [
    "public/app.js", "public/style.css", "public/assets/chunk.js.map", "public/assets/nested/chunk.js",
    "public/assets/logo.png", "public/robots.txt", "api/v1/notes.md", "lib/helper.js", "lib/v1.test.mjs",
    "lib/nested/v1.mjs", "node_modules/pkg/index.js", ".env", ".env.local", ".vercel/project.json",
    "README.md", "api/v1/ask.test.js",
])
def test_gate_reports_files_outside_the_expected_set(bundle, name):
    write(bundle / name, "export {};\n")

    findings, _ = gate.scan(bundle)

    assert {"path": name, "rule": "unexpected-file"} in findings


def test_gate_reports_source_map_files(bundle):
    write(bundle / "public/assets/index-a1b2c3.js.map", "{}\n")

    assert {"path": "public/assets/index-a1b2c3.js.map", "rule": "source-map-file"} in gate.scan(bundle)[0]


@pytest.mark.parametrize("name", ["public/index.html", "public/cases.js", "vercel.json", "package.json", "package-lock.json"])
def test_gate_reports_missing_required_files(bundle, name):
    (bundle / name).unlink()

    assert {"path": name, "rule": "missing-required-file"} in gate.scan(bundle)[0]


def test_gate_reports_symlinks_without_following_them(bundle, tmp_path):
    outside = write(tmp_path / "outside.js", "const base = 'http://" + LOOPBACK_NAME + "';\n")
    (bundle / "api/linked.js").symlink_to(outside)
    (bundle / "lib/linked").symlink_to(tmp_path, target_is_directory=True)

    findings, _ = gate.scan(bundle)

    assert {"path": "api/linked.js", "rule": "symlink"} in findings
    assert {"path": "lib/linked", "rule": "symlink"} in findings
    assert "loopback-host" not in rules(findings)


def test_gate_reports_a_file_over_four_mebibytes(bundle):
    write(bundle / "public/assets/large.js", b"0" * (4 * MIB + 1))

    assert {"path": "public/assets/large.js", "rule": "file-too-large"} in gate.scan(bundle)[0]


def test_gate_accepts_a_file_of_exactly_four_mebibytes(bundle):
    write(bundle / "public/assets/large.js", b"\n" * (4 * MIB))

    assert gate.scan(bundle)[0] == []


def test_gate_reports_a_total_over_eight_mebibytes(bundle):
    for index in range(3):
        write(bundle / f"public/assets/chunk-{index}.js", b"0" * (3 * MIB))

    findings, summary = gate.scan(bundle)

    assert findings == [{"path": ".", "rule": "total-too-large"}]
    assert summary["total_bytes"] > 8 * MIB


INDEX_CASES = [
    ("index-external-url", '<link rel="stylesheet" href="https://cdn.example.net/font.css">'),
    ("index-external-url", '<script type="module" src="//cdn.example.net/app.js"></script>'),
    ("index-external-url", '<link rel="icon" href="data:,">'),
    ("index-external-url", '<SCRIPT SRC="HTTP://cdn.example.net/app.js"></SCRIPT>'),
    ("index-inline-script", "<script>window.started = true;</script>"),
    ("index-inline-script", '<script type="module">\n  import "/assets/index-a1b2c3.js";\n</script>'),
    ("index-style-attribute", '<div id="extra" style="display:none"></div>'),
    ("index-style-attribute", "<div STYLE='color:red'></div>"),
    ("index-style-element", "<style>body{margin:0}</style>"),
    ("index-missing-asset", '<script type="module" src="/assets/index-missing.js"></script>'),
    ("index-missing-asset", '<link rel="stylesheet" href="../lib/v1.mjs">'),
]


@pytest.mark.parametrize("rule, fragment", INDEX_CASES)
def test_gate_reports_index_page_violations(bundle, rule, fragment):
    index = bundle / "public/index.html"
    index.write_text(GOOD_INDEX.replace('<div id="root"></div>', '<div id="root"></div>\n' + fragment), encoding="utf-8")

    findings, _ = gate.scan(bundle)

    assert {"path": "public/index.html", "rule": rule} in findings


def test_gate_does_not_echo_a_secret_carried_in_a_file_name(bundle, capsys):
    write(bundle / "public" / (PUBLISHER_KEY + ".js"), "export {};\n")

    code = gate.main([str(bundle)])

    captured = capsys.readouterr()
    assert code == 1
    assert PUBLISHER_KEY not in captured.out + captured.err
    assert "unexpected-file" in rules(json.loads(captured.out)["findings"])


KEY_ASSIGNMENT = "  api" + "_key = '" + "A1b2" * 5 + "'\n"


@pytest.mark.parametrize("gap", ["\n\n\n   \n\t\n", "\r\n" * 50, "\n" + " " * 300 + "\n"])
def test_gate_finds_a_key_assignment_after_blank_lines(bundle, gap):
    append(bundle / "lib/v1.mjs", gap + KEY_ASSIGNMENT)

    assert {"path": "lib/v1.mjs", "rule": "publisher-security-pattern"} in gate.scan(bundle)[0]


def test_gate_does_not_stall_on_long_runs_of_blank_lines(bundle):
    """The publisher pattern alone needs quadratic time here: about 11 s for 30,000 blank lines."""
    append(bundle / "lib/v1.mjs", "\n" * 30_000 + "export const later = 1;\n" + KEY_ASSIGNMENT)

    started = time.perf_counter()
    findings, _ = gate.scan(bundle)

    assert time.perf_counter() - started < 3
    assert findings == [{"path": "lib/v1.mjs", "rule": "publisher-security-pattern"}]


def test_gate_reuses_the_publisher_constants():
    assert gate.publisher_constant("SECURITY").search(PUBLISHER_KEY.encode())
    assert gate.publisher_constant("MAX_FILE") == 4 * MIB


# --- repository rules ----------------------------------------------------------------------


def test_release_tools_pass_the_architecture_rules():
    ci_gate_path = next((parent / "environment" / "ci-gate.py" for parent in HERE.parents
                         if (parent / "environment" / "ci-gate.py").is_file()), None)
    if ci_gate_path is None:
        pytest.skip("ci-gate.py is not reachable from this checkout")
    spec = importlib.util.spec_from_file_location("ci_gate", ci_gate_path)
    ci_gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ci_gate)

    for name in ("assemble-public-app.py", "public-bundle-gate.py"):
        assert ci_gate.violations(TOOLS / name) == []


def test_release_tools_and_their_tests_pass_the_publisher_rules():
    security = gate.publisher_constant("SECURITY")
    max_file = gate.publisher_constant("MAX_FILE")

    for path in (TOOLS / "assemble-public-app.py", TOOLS / "public-bundle-gate.py", HERE):
        data = path.read_bytes()
        data.decode("utf-8")
        assert b"\0" not in data and len(data) < max_file
        assert security.search(data) is None, path.name
        assert os.path.islink(path) is False
