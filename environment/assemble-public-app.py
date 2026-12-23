"""Assemble the Vercel deployment directory of the public app from the single UI source.

Usage (from the repo root):
    .venv/bin/python -B environment/assemble-public-app.py \
        --frontend-dist frontend/dist --vercel deploy/vercel --out <new empty directory>

The page comes from the frontend build (index.html, assets/, favicon.svg). Functions, the shared
library and the project files come from the Vercel project. Only `public/cases.js` is taken from the
Vercel project's public directory, because the legacy validator imports it; the old form page is
left behind. The script prints a JSON manifest (path, size, sha256) and never deploys anything.
Run `environment/public-bundle-gate.py` on the result before any deployment.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

VERCEL_FILES = (".vercelignore", "package-lock.json", "package.json", "vercel.json")
VERCEL_TREES = ("api", "lib")
LEGACY_PUBLIC_FILES = ("cases.js",)
FRONTEND_REQUIRED_FILES = ("index.html",)
FRONTEND_OPTIONAL_FILES = ("favicon.svg",)
FRONTEND_TREES = ("assets",)
EXCLUDED_NAMES = {"node_modules", ".vercel", ".git", "__pycache__"}
EXCLUDED_PREFIXES = (".env", ".private")
EXCLUDED_SUFFIXES = (".test.mjs",)


class AssemblyError(Exception):
    """The deployment directory cannot be assembled safely."""


def is_excluded(name):
    """Local bindings, private settings, dependencies and tests never reach a deployment."""
    return name in EXCLUDED_NAMES or name.startswith(EXCLUDED_PREFIXES) or name.endswith(EXCLUDED_SUFFIXES)


def _regular_file(path, label):
    if path.is_symlink():
        raise AssemblyError(f"symlink refused: {label}")
    if not path.is_file():
        raise AssemblyError(f"required file is missing: {label}")
    return path


def _source_root(path, label):
    if path.is_symlink():
        raise AssemblyError(f"symlink refused: {label}")
    if not path.is_dir():
        raise AssemblyError(f"directory is missing: {label}")
    return path


def _tree_files(root, label):
    """Every regular file below root, relative to root, refusing symlinks and special files."""
    _source_root(root, label)
    found = []
    pending = [root]
    while pending:
        directory = pending.pop()
        for entry in sorted(directory.iterdir()):
            if is_excluded(entry.name):
                continue
            shown = f"{label}/{entry.relative_to(root).as_posix()}"
            if entry.is_symlink():
                raise AssemblyError(f"symlink refused: {shown}")
            if entry.is_dir():
                pending.append(entry)
            elif entry.is_file():
                found.append(entry)
            else:
                raise AssemblyError(f"not a regular file: {shown}")
    return found


def plan_copies(frontend_dist, vercel_dir):
    """Return (source, destination) pairs sorted by destination. Reads directory listings only."""
    frontend_dist, vercel_dir = Path(frontend_dist), Path(vercel_dir)
    _source_root(frontend_dist, "frontend dist")
    _source_root(vercel_dir, "vercel project")
    plan = {}

    for name in VERCEL_FILES:
        plan[name] = _regular_file(vercel_dir / name, f"vercel project/{name}")
    for tree in VERCEL_TREES:
        files = _tree_files(vercel_dir / tree, f"vercel project/{tree}")
        if not files:
            raise AssemblyError(f"directory has no files: vercel project/{tree}")
        for source in files:
            plan[source.relative_to(vercel_dir).as_posix()] = source
    _source_root(vercel_dir / "public", "vercel project/public")
    for name in LEGACY_PUBLIC_FILES:
        plan[f"public/{name}"] = _regular_file(vercel_dir / "public" / name, f"vercel project/public/{name}")

    for name in FRONTEND_REQUIRED_FILES:
        plan[f"public/{name}"] = _regular_file(frontend_dist / name, f"frontend dist/{name}")
    for name in FRONTEND_OPTIONAL_FILES:
        candidate = frontend_dist / name
        if candidate.is_symlink() or candidate.exists():
            plan[f"public/{name}"] = _regular_file(candidate, f"frontend dist/{name}")
    for tree in FRONTEND_TREES:
        files = _tree_files(frontend_dist / tree, f"frontend dist/{tree}")
        if not files:
            raise AssemblyError(f"directory has no files: frontend dist/{tree}")
        for source in files:
            plan[f"public/{source.relative_to(frontend_dist).as_posix()}"] = source

    return [(plan[destination], destination) for destination in sorted(plan)]


def _is_within(path, parent):
    return path == parent or parent in path.parents


def check_output_directory(out, sources):
    """The output must be new or empty, must not be a symlink and must not overlap a source."""
    out = Path(out)
    if out.is_symlink():
        raise AssemblyError("symlink refused: output directory")
    if out.exists() and not out.is_dir():
        raise AssemblyError("output path is not a directory")
    if out.is_dir() and any(out.iterdir()):
        raise AssemblyError("output directory is not empty; choose a new directory")
    resolved = out.resolve()
    for source in sources:
        source = Path(source).resolve()
        if _is_within(resolved, source) or _is_within(source, resolved):
            raise AssemblyError("output directory overlaps a source directory")


def _copy_regular_file(source, destination):
    """Copy without following a link that appeared after planning; return (size, sha256)."""
    digest, size = hashlib.sha256(), 0
    descriptor = os.open(source, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(descriptor, "rb") as reader, open(destination, "xb") as writer:
        for block in iter(lambda: reader.read(1024 * 1024), b""):
            writer.write(block)
            digest.update(block)
            size += len(block)
    return size, digest.hexdigest()


def assemble(frontend_dist, vercel_dir, out):
    """Plan first, then write. Returns the manifest: one {path, size, sha256} per written file."""
    out = Path(out)
    check_output_directory(out, (frontend_dist, vercel_dir))
    plan = plan_copies(frontend_dist, vercel_dir)
    out.mkdir(parents=True, exist_ok=True)
    manifest = []
    for source, destination in plan:
        target = out / destination
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            size, sha256 = _copy_regular_file(source, target)
        except OSError as error:
            raise AssemblyError(f"copy failed: {destination} ({error.strerror or type(error).__name__})") from None
        manifest.append({"path": destination, "size": size, "sha256": sha256})
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--frontend-dist", required=True, type=Path, help="output of `npm run build` in frontend/")
    parser.add_argument("--vercel", required=True, type=Path, help="the Vercel project directory (deploy/vercel)")
    parser.add_argument("--out", required=True, type=Path, help="a new or empty directory to assemble into")
    args = parser.parse_args(argv)
    try:
        manifest = assemble(args.frontend_dist, args.vercel, args.out)
    except AssemblyError as error:
        print(f"assemble-public-app: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"file_count": len(manifest), "total_bytes": sum(entry["size"] for entry in manifest),
                      "files": manifest}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
