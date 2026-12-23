"""Snapshot approved project files, verify the exact GitHub run and deliver a versioned WSL release."""
import argparse
import datetime as dt
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import time
import zipfile
from urllib.parse import parse_qs, urlsplit

REPO = "procloudkim/2026-autorag-hackathon"
ROOT = Path(__file__).resolve().parents[1]
STATE = Path.home() / ".local/state/riskgraph-publisher"
RELEASES = Path.home() / ".local/share/riskgraph/releases"
OPS = Path.home() / "autorag-hackathon-output/2026-12-10"
WORKFLOW = ".github/workflows/riskgraph.yml"
PAGES_WORKFLOW = ".github/workflows/history-refresh.yml"
DEADLINE = dt.datetime.fromisoformat("2026-12-10T23:59:00+09:00")
WATCH_ACTIVE = False
MAX_FILE = 4 * 1024 * 1024
MAX_BLOB = 40 * 1024 * 1024
DEMO_HTML = "docs/index.html"
DEMO_MOVIE = "docs/media/riskgraph-demo.mp4"
APPROVED_DEMO = {
    DEMO_HTML: (25080, "954d837a404ebc58945babc84a385c6824183067e628154db31e93c2114e1ccf"),
    DEMO_MOVIE: (19477268, "a406e17f8f6caadc7a13cedd096f9ae009f7a0bfb2d5881fb3f43baf477d0dc1"),
}
# Publish only the reviewed deployment sources. Local project bindings and secrets stay outside Git.
DEPLOY_FILES = {
    "deploy/history/index.html", "deploy/history/style.css", "deploy/history/app.js",
    "deploy/history/history.mjs", "deploy/history/history.test.mjs",
    "deploy/history/comparison.svg", "deploy/history/data.json",
    "deploy/README.md",
    "deploy/vercel/.vercelignore", "deploy/vercel/vercel.json", "deploy/vercel/package.json",
    "deploy/vercel/package-lock.json", "deploy/vercel/request.test.mjs", "deploy/vercel/api/analysis.js",
    "deploy/vercel/lib/mailbox.mjs", "deploy/vercel/lib/request.mjs", "deploy/vercel/public/index.html",
    "deploy/vercel/public/app.js", "deploy/vercel/public/cases.js", "deploy/vercel/public/style.css",
    "deploy/wsl/public_result.py", "deploy/wsl/test_public_result.py", "deploy/wsl/worker.mjs",
    "deploy/wsl/riskgraph-public-api.service", "deploy/wsl/riskgraph-public-worker.service.in",
    # Research workspace transport: one function file per route, the shared rules, the worker core and the simulator.
    "deploy/vercel/lib/v1.mjs", "deploy/vercel/v1.test.mjs", "deploy/vercel/api/v1/companies.js",
    "deploy/vercel/api/v1/workspace.js", "deploy/vercel/api/v1/screener.js", "deploy/vercel/api/v1/cases.js",
    "deploy/vercel/api/v1/ask.js", "deploy/vercel/api/v1/result.js", "deploy/wsl/public_ask.py",
    "deploy/wsl/test_public_ask.py", "deploy/wsl/worker-core.mjs", "deploy/wsl/worker.test.mjs",
    "deploy/dev/serve.mjs", "deploy/dev/fs-mailbox.mjs",
}
FILING_DIR = "data/filing-recipe/"
FILING_FILES = {FILING_DIR + name for name in ("hydrate.py", "source-catalog.jsonl", "README.md")}
CATALOG_FIELDS = set("cutoff dart_corp_code document_id filing_company index_company_label index_html_sha256 "
                     "index_title official_list_url parts published_at receipt_no source_url time_partition title title_screen".split())
SECTION_FIELDS = set("capture_id document_number element_id raw_bytes section_title sha256 source_kind source_url text_sha256".split())
FILING_URLS = {
    "/dsaf001/main.do": {"rcpNo"},
    "/dsab007/detailSearch.ax": {"currentPage", "endDate", "maxResults", "series", "sort", "startDate", "textCrpNm"},
    "/report/viewer.do": {"dcmNo", "dtd", "eleId", "length", "offset", "rcpNo"},
}
ROOT_FILES = {"AGENTS.md", "PRD.md", "README.md", "GLOSSARY.md", "ARCHITECTURE.md", "ONTOLOGY.md",
              "EVALUATION.md", "DATA_MANIFEST.md", "SECURITY.md", "pyproject.toml", "uv.lock",
              "docker-compose.yml", ".gitignore", ".python-version", ".env.example", "app.py",
              "streamlit_app.py", "Makefile", "LICENSE", "pytest.ini", "conftest.py"}
TREES = {"src", "app", "backend", "frontend", "riskgraph", "db", "tests", "docs", "scripts", "environment",
         "etl", "pipeline", "pipelines", "ingestion"}
SUFFIX = {".py", ".md", ".toml", ".sql", ".cypher", ".yml", ".yaml", ".json", ".txt", ".sh",
          ".ts", ".tsx", ".js", ".jsx", ".html", ".css", ".csv", ".gitkeep"}
DENIED_NAMES = {".aws", ".ssh", ".codex", ".agents", ".scratch", ".git", ".venv", "node_modules",
                "__pycache__", "credentials", "credentials.json", "secrets.json", "qwen.env"}
SECURITY = re.compile(rb"(?:-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9]{24,}|"
                      rb"github_pat_[A-Za-z0-9_]{35,}|AKIA[A-Z0-9]{16}|sk-[A-Za-z0-9_-]{22,}|"
                      rb"(?im:^\s*(?:[A-Z_]*(?:api[_-]?key|auth[_-]?token|access[_-]?token|secret[_-]?key))"
                      rb"\s*[:=]\s*['" + b'"' + rb"][a-zA-Z0-9_./+=-]{16,}['" + b'"' + rb"]))")
SELF = {WORKFLOW, PAGES_WORKFLOW, "environment/build-pages.py", "environment/release-publisher.py", "environment/ci-gate.py",
        "tests/test_release_publisher.py", "docs/release-automation.md"}


class Hold(Exception):
    """Human correction or a later poll may resolve this condition."""


class FailedCI(Hold):
    pass


def safe_path(name):
    return bool(name) and not (name.startswith("/") or "\\" in name or ":" in name or
        any(part in ("", ".", "..") for part in name.split("/")) or any(ord(c) < 32 for c in name))


RECORDS_PATH = re.compile(
    r"records/(?:README\.md|control/(?:[^/]+\.md|acks/[^/]+\.json)|"
    r"operations/(?:AGENTS\.md|docs/implementation-readiness\.md|submission-env-status\.md|"
    r"2026-12-10/(?:[^/]+\.(?:md|yaml|json)|acks/[^/]+\.json|adr/[^/]+\.md|monitor\.py|"
    r"video/(?:creative-references\.md|windows-api-verification\.json)))|"
    r"windows-audit/(?:audit\.py|test_audit\.py|ADR\.md|README\.md|evidence\.json)|"
    r"preparation/[^/]+\.(?:md|tsv))"
)


def managed(name):
    if not safe_path(name):
        return False
    if name == DEMO_HTML or name.startswith("docs/media/"):
        return name in {DEMO_HTML, DEMO_MOVIE} and name in APPROVED_DEMO
    path = PurePosixPath(name)
    if name in DEPLOY_FILES or name in FILING_FILES or name in ROOT_FILES or name in {WORKFLOW, PAGES_WORKFLOW} or RECORDS_PATH.fullmatch(name) or name in {
        "data/manifest.jsonl", "data/web-evidence.json", "data/dev03-sources.json", "data/README-dev03.md", "data/README-web-evidence.md"
    }:
        return True
    if path.parts[0] not in TREES or any(p.lower() in DENIED_NAMES or p.startswith(".env") for p in path.parts):
        return False
    if path.parts[0] == "tests" and "fixtures" in path.parts and path.suffix.lower() in {".xml", ".tsv", ".jsonl"}:
        return True
    if path.name in {"2026-12-10-Qwen-API-이용-안내.md", "2026-12-10-해커톤-본선-안내.md"}:
        return False
    return path.suffix.lower() in SUFFIX or path.name in {".gitkeep", "Dockerfile", "evaluate", "session-status",
                                                          "qwen-check", "qwen-setup", "start-release-publisher"}


def validate_filing_catalog(data):
    try:
        entries = [json.loads(line) for line in data.splitlines() if line.strip()]
        if not entries:
            raise ValueError()
        for row in entries:
            if set(row) != CATALOG_FIELDS or not isinstance(row["parts"], list):
                raise ValueError()
            for item, fields in [(row, CATALOG_FIELDS), *((part, SECTION_FIELDS) for part in row["parts"])]:
                if set(item) != fields:
                    raise ValueError()
                for key, value in item.items():
                    if key == "parts":
                        continue
                    if key in {"source_url", "official_list_url"}:
                        url = urlsplit(value)
                        if (url.scheme != "https" or url.netloc != "dart.fss.or.kr" or url.fragment or
                                set(parse_qs(url.query, keep_blank_values=True)) != FILING_URLS.get(url.path)):
                            raise ValueError()
                    elif not isinstance(value, (str, int)) or len(str(value)) > 256:
                        raise ValueError()
    except (ValueError, TypeError, KeyError, AttributeError) as error:
        raise Hold("filing catalog must contain only bounded official DART metadata") from error


def validate_blob(name, data):
    if not managed(name):
        raise Hold("blocked staged path: " + name)
    if name in FILING_FILES and re.search(rb"/home/[^/\s]+/|/mnt/[A-Za-z]/|(?<![A-Za-z])[A-Za-z]:[\\/]|\\\\wsl", data):
        raise Hold("local path in filing recipe: " + name)
    if name == FILING_DIR + "source-catalog.jsonl":
        validate_filing_catalog(data)
    if name in APPROVED_DEMO:
        if (len(data), hashlib.sha256(data).hexdigest()) != APPROVED_DEMO[name]:
            raise Hold("reviewed demo checksum or size changed: " + name)
        if name == DEMO_MOVIE:
            if data[4:8] != b"ftyp" or SECURITY.search(data):
                raise Hold("invalid approved MP4: " + name)
            return
    if len(data) > MAX_FILE or b"\0" in data or SECURITY.search(data):
        raise Hold("blocked staged path or content: " + name)
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise Hold("non-UTF8 data: " + name) from error
    if name == ".env.example":
        for line in data.decode().splitlines():
            if re.match(r"^[A-Z0-9_]*(KEY|TOKEN|PASSWORD)=", line) and line.split("=", 1)[1].strip():
                raise Hold("credential placeholders must be empty in .env.example")


def validate_status(entries):
    for status, path in entries:
        if status not in ("A", "M") or not managed(path):
            raise Hold("refused stage operation " + status + " on " + path)


def match_run(runs, sha, event):
    relevant = [r for r in runs if r.get("head_sha") == sha and r.get("event") == event and
                r.get("path") == WORKFLOW and (r.get("head_repository") or {}).get("full_name") == REPO]
    return max(relevant, key=lambda r: r["id"], default=None)


def stop_reason():
    if dt.datetime.now(dt.timezone.utc) >= DEADLINE:
        return "deadline"
    if (STATE / "PAUSE").exists():
        return "manual pause"
    if (OPS / "logs/submission.verified").is_file():
        return "verified receipt"
    status = OPS / "STATUS.json"
    if status.exists():
        try:
            doc = json.loads(status.read_text())
        except (OSError, ValueError) as error:
            raise Hold("submission status is being updated") from error
        if not isinstance(doc, dict):
            raise Hold("submission status must be an object")
        submitted = doc.get("submission")
        if (doc.get("stop_reason") == "verified_submission" or submitted == "VERIFIED" or
                doc.get("submission_confirmed") is True or isinstance(submitted, dict) and submitted.get("confirmed") is True):
            return "confirmed submission"
    return None


def cmd(args, *, env=None, data=None, timeout=90, cwd=ROOT, ok=(0,)):
    if WATCH_ACTIVE:
        remaining = (DEADLINE - dt.datetime.now(dt.timezone.utc)).total_seconds()
        reason = stop_reason()
        if reason or remaining <= 0:
            raise Hold(reason or "deadline")
        timeout = min(timeout, remaining)
    try:
        p = subprocess.run(args, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd,
                           env=env, timeout=timeout)
    except subprocess.TimeoutExpired as error:
        raise Hold(Path(str(args[0])).name + ": timeout") from error
    if p.returncode not in ok:
        text = p.stderr.decode(errors="replace")
        code = re.search(r"HTTP (?:4|5)\d\d|GH\d{3}|non-fast-forward|not permitted|Authentication failed|"
                         r"rate limit|workflow scope|refusing to allow|Merge blocked", text, re.I)
        raise Hold(f"{Path(str(args[0])).name} {str(args[1])[:36]} exit={p.returncode} " +
                   (code.group(0) if code else "see local credential, permissions, CI or remote branch"))
    return p.stdout


def git(*args, **kwargs):
    return cmd(["git", *args], **kwargs)


def gh():
    for executable in (os.environ.get("RISKGRAPH_GH"), shutil.which("gh.exe"), shutil.which("gh")):
        if executable and Path(executable).is_file():
            return executable
    raise Hold("authenticated GitHub CLI is unavailable")


def api(path, method="GET", fields=None, binary=False):
    args = [gh(), "api", "--method", method, f"repos/{REPO}/{path}" if path else f"repos/{REPO}"]
    data = None
    if fields is not None:
        args += ["--input", "-"]
        data = json.dumps(fields).encode()
    raw = cmd(args, data=data, timeout=120)
    return raw if binary else json.loads(raw)


def log(event, **fields):
    item = {"at": dt.datetime.now(dt.timezone.utc).isoformat(), "event": event, **fields}
    line = json.dumps(item, ensure_ascii=False)
    print(line, flush=True)
    with (STATE / "events.jsonl").open("a") as f:
        f.write(line + "\n")


def save(path, value):
    tmp = path.with_suffix(".next")
    tmp.write_text(json.dumps(value, indent=2) + "\n")
    os.replace(tmp, path)


def sha(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{40}", value):
        raise Hold("unexpected Git SHA")
    return value


def remote_head():
    remote = git("remote", "get-url", "origin").decode().strip()
    if remote.lower().rstrip("/").removesuffix(".git") not in {
        "https://github.com/" + REPO.lower(), "git@github.com:" + REPO.lower()
    }:
        raise Hold("origin is not the authorized repository")
    git("fetch", "--no-tags", "origin", "refs/heads/main")
    return sha(git("rev-parse", "FETCH_HEAD").decode().strip())


def tree(rev):
    raw = git("ls-tree", "-rz", rev)
    result = {}
    for row in raw.rstrip(b"\0").split(b"\0") if raw else []:
        meta, path = row.split(b"\t", 1)
        mode, kind, oid = meta.decode().split(" ")
        result[path.decode()] = (mode, oid)
    return result


def snapshot(base, previous, stable=None):
    upstream = tree(base)
    prior = tree(previous)
    env = {**os.environ, "GIT_INDEX_FILE": str(STATE / "snapshot.index")}
    git("read-tree", base, env=env)
    listing = git("ls-files", "--cached", "--others", "--exclude-standard", "-z").decode().split("\0")
    names = sorted({n for n in listing if managed(n)} | {n for n in upstream if managed(n)} | set(APPROVED_DEMO))
    observed = {}
    for name in names:
        p = ROOT / name
        if not p.exists() and name in upstream:
            raise Hold("tracked path removed or renamed: " + name)
        if not p.exists():
            continue
        if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(ROOT):
            raise Hold("unsupported file type: " + name)
        size_limit = APPROVED_DEMO[name][0] if name == DEMO_MOVIE and name in APPROVED_DEMO else MAX_FILE
        if p.stat().st_size > size_limit:
            raise Hold("large source path: " + name)
        data = p.read_bytes()
        mode = "100755" if p.stat().st_mode & stat.S_IXUSR else "100644"
        oid = git("hash-object", "--stdin", data=data).decode().strip()
        if upstream.get(name) == (mode, oid):
            continue
        if prior.get(name) != upstream.get(name):
            raise Hold("upstream and source differ; reconcile " + name)
        validate_blob(name, data)
        signature = mode + ":" + oid
        observed[name] = signature
        if stable is not None and stable.get(name) != signature:
            continue
        git("hash-object", "-w", "--stdin", data=data)
        git("update-index", "--add", "--cacheinfo", mode, oid, name, env=env)
    diff = git("diff", "--cached", "--no-renames", "--name-status", "-z", base, env=env).decode().split("\0")
    entries = list(zip(diff[0:-1:2], diff[1:-1:2]))
    validate_status(entries)
    total = 0
    for _, name in entries:
        current = git("show", ":" + name, env=env)
        validate_blob(name, current)
        total += len(current)
    if total > MAX_BLOB:
        raise Hold("snapshot size exceeds limit")
    newtree = sha(git("write-tree", env=env).decode().strip())
    return newtree, [n for _, n in entries], observed


def wait_green(head, event):
    runs = api("actions/runs?event=" + event + "&head_sha=" + head + "&per_page=30")
    run = match_run(runs.get("workflow_runs", []), head, event)
    if not run or run.get("status") != "completed":
        return None
    if run.get("conclusion") != "success":
        raise FailedCI(f"{event} CI is {run.get('conclusion')} for {head}, run {run['id']}")
    jobs = api(f"actions/runs/{run['id']}/jobs")["jobs"]
    if not any(j["name"] == "riskgraph-verify" and j["conclusion"] == "success" for j in jobs):
        raise Hold("required verification job not green")
    return run["id"]


def deliver(head, runid):
    dest = RELEASES / sha(head)
    dest.mkdir(parents=True, exist_ok=True)
    artifacts = api(f"actions/runs/{runid}/artifacts")["artifacts"]
    hits = [a for a in artifacts if a["name"] == "riskgraph-" + head and not a["expired"]]
    if len(hits) != 1 or hits[0]["size_in_bytes"] > MAX_BLOB:
        raise Hold("missing or oversized main artifact")
    raw = api(f"actions/artifacts/{int(hits[0]['id'])}/zip", binary=True)
    digest = hits[0].get("digest")
    if digest and digest != "sha256:" + hashlib.sha256(raw).hexdigest():
        raise Hold("artifact ZIP digest mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if sorted(z.namelist()) != ["REVISION", "SHA256SUMS", "riskgraph.tar.gz"] or any(
                i.file_size > MAX_BLOB for i in z.infolist()):
            raise Hold("invalid outer artifact layout")
        package = z.read("riskgraph.tar.gz")
        if z.read("REVISION").decode().strip() != head or z.read("SHA256SUMS").decode().split() != [
                hashlib.sha256(package).hexdigest(), "riskgraph.tar.gz"]:
            raise Hold("artifact revision or checksum mismatch")
    expected = tree(head)
    with tarfile.open(fileobj=io.BytesIO(package), mode="r:gz") as tar:
        members = tar.getmembers()
        if sum(x.size for x in members) > 150 * 1024 * 1024 or any(
                not safe_path(m.name) or not (m.isfile() or m.isdir()) for m in members):
            raise Hold("unsafe artifact member")
        files = {m.name for m in members if m.isfile()}
        if files != set(expected):
            raise Hold("archive file manifest does not match merged Git tree")
        for m in members:
            if not m.isfile():
                continue
            data = tar.extractfile(m).read()
            if hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() != expected[m.name][1]:
                raise Hold("artifact content diverged from merged Git tree")
        source = dest / "source"
        source.mkdir(exist_ok=True)
        tar.extractall(source, filter="data")
    uv = shutil.which("uv") or str(Path.home() / ".local/bin/uv")
    target = dest / "venv"
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    cache = Path.home() / ".cache/riskgraph-readiness/cp3153-uv01313"
    cache_uv, wheel_dir = cache / "bin/uv", cache / "wheels"
    if cache_uv.is_file() and wheel_dir.is_dir():
        import tomllib
        packages = [p for p in tomllib.loads((source / "uv.lock").read_text())["package"]
                    if "registry" in p.get("source", {})]
        by_hash = {w["hash"]: (p["name"], p["version"]) for p in packages for w in p.get("wheels", [])}
        verified = {}
        for wheel in wheel_dir.glob("*.whl"):
            with wheel.open("rb") as f:
                digest = "sha256:" + hashlib.file_digest(f, "sha256").hexdigest()
            if digest in by_hash:
                verified[by_hash[digest]] = digest
        if verified and set(verified) == {(p["name"], p["version"]) for p in packages}:
            uv, target = str(cache_uv), dest / "offline-verified"
            env.update(UV_CACHE_DIR=str(cache / "uv-cache"), UV_OFFLINE="true")
            if not (target / "bin/python").is_file():
                cmd([uv, "venv", "--python", str((ROOT / ".venv/bin/python").resolve()), str(target)],
                    env=env, cwd=source)
            requirements = dest / "verified-requirements.txt"
            requirements.write_text("".join(f"{n}=={v} --hash={h}\n" for (n, v), h in sorted(verified.items())))
            cmd([uv, "pip", "sync", "--python", str(target / "bin/python"), "--no-index",
                 "--find-links", str(wheel_dir), "--require-hashes", str(requirements)], env=env, cwd=source)
    env["UV_PROJECT_ENVIRONMENT"] = str(target)
    install = [uv, "sync", "--frozen", "--group", "dev"]
    local_python = ROOT / ".venv/bin/python"
    pin = source / ".python-version"
    if pin.is_file() and local_python.exists():
        version = cmd([str(local_python), "--version"]).decode().strip().split()[-1]
        if version == pin.read_text().strip():
            install += ["--python", str(local_python.resolve())]
    cmd(install, cwd=source, env=env, timeout=720)
    p = cmd([str(target / "bin/python"), "-B", "db/scripts/smoke.py", "duckdb"], cwd=source, env=env)
    if b"PASS duckdb" not in p:
        raise Hold("release smoke did not pass")
    smoke = "DuckDB PASS"
    if (source / "src/riskgraph/api.py").is_file():
        check = ("from fastapi.testclient import TestClient; from riskgraph.api import app; "
                 "response = TestClient(app).get('/openapi.json'); "
                 "assert response.status_code == 200 and 'post' in response.json()['paths']['/analyze']")
        cmd([str(target / "bin/python"), "-B", "-c", check],
            cwd=source, env={**env, "PYTHONPATH": str(source / "src")})
        smoke += ", FastAPI /analyze schema PASS"
    save(RELEASES / "current.json", {"sha": head, "run": runid, "directory": str(source),
                                    "checksum": hashlib.sha256(package).hexdigest(), "python": str(target / "bin/python"), "smoke": smoke})
    log("delivered", sha=head, run=runid, path=str(source), smoke=smoke)


def fix_branch(s, pending, newbase):
    head = pending["head"]
    if newbase == pending["base"]:
        tx, paths, seen = snapshot(head, head, pending.get("fix_seen", {}))
        pending["fix_seen"] = seen
        if not paths:
            return bool(seen)
    else:
        tx, paths, _ = snapshot(newbase, s["last_base"])
    changes = git("diff-tree", "--no-renames", "--name-status", "-r", "-z", head, tx).decode().split("\0")
    validate_status(list(zip(changes[0:-1:2], changes[1:-1:2])))
    parents = ["-p", head]
    if newbase != pending["base"]:
        parents += ["-p", newbase]
    revision = sha(git("commit-tree", tx, *parents, "-m", "fix: revalidate updated RiskGraph snapshot").decode().strip())
    pending.update(head=revision, base=newbase, pushed=False, paths=paths)
    pending.pop("fix_seen", None)
    log("pr-updated", head=revision, previous=head, branch=pending["branch"])
    return True


def expected_visibility():
    pin = STATE / "publication.json"
    if pin.is_symlink():
        raise Hold("symbolic publication control file")
    if not pin.exists():
        return "private"
    st = pin.stat()
    if not stat.S_ISREG(st.st_mode) or stat.S_IMODE(st.st_mode) != 0o600 or st.st_uid != os.getuid():
        raise Hold("publication control file must be owned by this user and mode 0600")
    data = json.loads(pin.read_text())
    if (set(data) != {"repo", "visibility", "source_main", "pages_commit"} or
            data["repo"] != REPO or data["visibility"] != "public"):
        raise Hold("publication control file does not match authorized target")
    sha(data["source_main"])
    sha(data["pages_commit"])
    return "public"


def verify_settings(info, visibility=None):
    expected = expected_visibility() if visibility is None else visibility
    if (expected not in {"private", "public"} or info.get("full_name") != REPO or
            info.get("visibility") != expected or info.get("delete_branch_on_merge") is not False):
        raise Hold("repository identity, visibility or automatic branch deletion differs from authorized settings")


def authorize_public(baseline):
    state = json.loads((STATE / "state.json").read_text())
    proof = json.loads((STATE / "demo-pages-candidate.json").read_text())
    if sha(state["baseline"]) != baseline or proof["branch"] != "codex/demo-pages":
        raise Hold("publication baseline or Pages branch differs")
    main, pages = sha(proof["source_main"]), sha(proof["candidate"])
    verify_settings(api(""), "public")
    current = remote_head()
    git("merge-base", "--is-ancestor", baseline, main)
    git("merge-base", "--is-ancestor", main, current)
    if api("git/ref/heads/codex/demo-pages")["object"]["sha"] != pages or not wait_green(main, "push"):
        raise Hold("verified Pages ref or successful source main required")
    pin = {"repo": REPO, "visibility": "public", "source_main": main, "pages_commit": pages}
    control = STATE / "publication.json"
    if control.exists():
        if expected_visibility() != "public" or json.loads(control.read_text()) != pin:
            raise Hold("refusing to replace a different authorized release pin")
    else:
        save(control, pin)
    log("visibility-authorized", visibility="public", main=main, pages=pages)


def advance(s):
    pending = s.get("pending")
    if not pending:
        base = remote_head()
        git("merge-base", "--is-ancestor", s["baseline"], base)
        tx, paths, seen = snapshot(base, s["last_base"], s.get("seen", {}))
        s["seen"] = seen
        if not paths:
            return "debounce" if seen else "idle"
        verify_settings(api(""))
        msg = "feat: publish verified RiskGraph updates\n\nFiles: " + ", ".join(paths[:12])
        head = sha(git("commit-tree", tx, "-p", base, "-F", "-", data=msg.encode()).decode().strip())
        s["pending"] = {"base": base, "head": head, "branch": "codex/ralph-" + head[:14], "paths": paths}
        log("snapshot", head=head, count=len(paths))
        return "snapshot"
    head, branch = pending["head"], pending["branch"]
    if not pending.get("pushed"):
        verify_settings(api(""))
        git("push", "origin", head + ":refs/heads/" + branch)
        pending["pushed"] = True
        log("pushed", head=head, branch=branch)
        return "pushed"
    if not pending.get("pr"):
        owner = REPO.split("/")[0]
        prs = api("pulls?state=all&base=main&head=" + owner + ":" + branch)
        pr = next((p for p in prs if p["head"]["sha"] == head), None)
        if not pr:
            verify_settings(api(""))
            pr = api("pulls", "POST", {"title": "RiskGraph changes " + head[:10], "body":
                "Automated source snapshot. Merge is gated on the exact riskgraph-verify CI result.",
                "head": branch, "base": "main", "draft": False})
        pending["pr"] = int(pr["number"])
        log("pr", number=pending["pr"], head=head)
        return "pr"
    number = int(pending["pr"])
    pr = api(f"pulls/{number}")
    if pr["head"]["sha"] != head or pr["base"]["ref"] != "main":
        raise Hold("PR head/base changed")
    if not pr.get("merged"):
        if pr["state"] != "open":
            raise Hold("PR closed without merge")
        try:
            checkid = wait_green(head, "pull_request")
        except FailedCI:
            if fix_branch(s, pending, remote_head()):
                return "revalidating"
            raise
        if not checkid:
            return "waiting-pr-ci"
        newbase = remote_head()
        if newbase != pending["base"]:
            if fix_branch(s, pending, newbase):
                return "revalidating"
            raise Hold("base moved; revalidation required")
        verify_settings(api(""))
        result = api(f"pulls/{number}/merge", "PUT", {"sha": head, "merge_method": "merge"})
        if not result.get("merged"):
            raise Hold("GitHub did not confirm merge")
        log("merged", pr=number, head=head, ci=checkid, merge=result.get("sha"))
        return "merged"
    merge = sha(pr["merge_commit_sha"])
    main = remote_head()
    git("merge-base", "--is-ancestor", merge, main)
    runid = wait_green(merge, "push")
    if not runid:
        return "waiting-main-ci"
    deliver(merge, runid)
    s["last_base"] = merge
    s["pending"] = None
    s["seen"] = {}
    return "delivered"


def standby_tick(baseline):
    reason = stop_reason()
    if reason:
        return "stop: " + reason
    result = subprocess.run(["systemctl", "--user", "show", "riskgraph-release-publisher.service",
                             "--property=ActiveState", "--value"], capture_output=True, text=True, timeout=8)
    state = result.stdout.strip()
    if result.returncode or state not in {"active", "activating", "deactivating", "reloading", "inactive", "failed"}:
        raise Hold("primary unit state is unknown")
    if state not in {"inactive", "failed"}:
        return "primary-" + state
    child = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), "--once", "--baseline", baseline])
    return "recovery-cycle" if child.returncode == 0 else "recovery-wait"


def run_standby(baseline, interval):
    previous = None
    while True:
        try:
            state = standby_tick(baseline)
        except (OSError, Hold, subprocess.TimeoutExpired) as error:
            state = "hold: " + (str(error) if isinstance(error, Hold) else type(error).__name__)
        if state != previous:
            log("standby", value=state)
            previous = state
        if state.startswith("stop: "):
            return 0
        remaining = (DEADLINE - dt.datetime.now(dt.timezone.utc)).total_seconds()
        if remaining <= 0:
            return 0
        time.sleep(min(max(4, interval), remaining))


def main():
    global WATCH_ACTIVE
    WATCH_ACTIVE = True
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline", required=True)
    p.add_argument("--once", action="store_true")
    p.add_argument("--standby", action="store_true", help="Recover only when the primary unit is inactive until today's cutoff.")
    p.add_argument("--enable-public", action="store_true",
                   help="Pin the reviewed existing public repository and Pages release for subsequent CI publishing.")
    p.add_argument("--interval", type=int, default=12)
    args = p.parse_args()
    os.umask(0o077)
    STATE.mkdir(parents=True, exist_ok=True)
    if args.standby:
        return run_standby(sha(args.baseline), args.interval)
    if args.enable_public:
        authorize_public(sha(args.baseline))
        return 0
    lock = (STATE / "publisher.lock").open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("A publisher already holds the lock")
    base = sha(args.baseline)
    statefile = STATE / "state.json"
    s = json.loads(statefile.read_text()) if statefile.exists() else {
        "baseline": base, "last_base": base, "pending": None}
    if s["baseline"] != base:
        raise SystemExit("publisher baseline differs from the saved state")
    last = None
    while dt.datetime.now(dt.timezone.utc) < DEADLINE:
        try:
            reason = stop_reason()
            if reason:
                log("stop", reason=reason)
                break
            stage = advance(s)
            save(statefile, s)
        except (OSError, ValueError, Hold, KeyError, tarfile.TarError, zipfile.BadZipFile) as error:
            stage = "hold: " + (str(error) if isinstance(error, Hold) else type(error).__name__)
        if stage != last:
            log("state", value=stage)
            last = stage
        if args.once:
            return 2 if stage.startswith("hold") else 0
        time.sleep(max(4, args.interval) if stage in ("idle", "debounce") or "waiting" in stage or "hold" in stage else 1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
