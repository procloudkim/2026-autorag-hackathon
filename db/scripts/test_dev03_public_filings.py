import json
import subprocess
import sys

import pytest

import dev03_evidence
import dev03_etl


def test_public_catalog_rebuild_dispatches_hydration_and_prints_one_receipt(monkeypatch, tmp_path, capsys):
    calls = []
    work = tmp_path / "run"
    catalog = work / "public-filings/as_of/document-inputs.jsonl"

    def hydrate(command, **kwargs):
        calls.append(command)
        assert kwargs["capture_output"] and kwargs["check"]
        catalog.parent.mkdir(parents=True)
        catalog.write_text('{"time_partition":"as_of"}\n')
        return subprocess.CompletedProcess(command, 0, stdout=b'{"capture_parts":49}\n')

    def rebuild(options):
        assert options.filings == catalog
        assert options.fetch
        return {"status": "ok", "documents": 36}

    monkeypatch.setattr(dev03_evidence.subprocess, "run", hydrate)
    monkeypatch.setattr(dev03_etl, "rebuild", rebuild)
    monkeypatch.setattr(sys, "argv", ["dev03_evidence", "rebuild", "--public-filings", "--fetch", "--work-dir", str(work)])
    assert dev03_evidence.main() == 0
    assert calls == [[sys.executable, "-B", str(dev03_evidence.ROOT / "data/filing-recipe/hydrate.py"),
                      "--output", str(work / "public-filings")]]
    assert json.loads(capsys.readouterr().out) == {"status": "ok", "documents": 36}


@pytest.mark.parametrize("mode", ["conflict", "process_failure", "missing_output"])
def test_public_filings_failure_has_one_safe_receipt(monkeypatch, tmp_path, capsys, mode):
    def hydrate(command, **kwargs):
        if mode == "process_failure":
            raise subprocess.CalledProcessError(1, command, stderr=b"private child output")
        assert mode == "missing_output"
        return subprocess.CompletedProcess(command, 0, stdout=b'{}')

    def unexpected_rebuild(options):
        pytest.fail("failed hydration must not enter rebuild")

    argv = ["dev03_evidence", "rebuild", "--public-filings", "--work-dir", str(tmp_path)]
    if mode == "conflict":
        argv.extend(["--filings", str(tmp_path / "supplied.jsonl")])
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(dev03_evidence.subprocess, "run", hydrate)
    monkeypatch.setattr(dev03_etl, "rebuild", unexpected_rebuild)
    assert dev03_evidence.main() != 0
    output = capsys.readouterr()
    assert json.loads(output.out)["status"] == "failed"
    assert "private child output" not in output.out + output.err


def test_existing_catalog_rebuild_does_not_hydrate(monkeypatch, tmp_path, capsys):
    catalog = tmp_path / "existing.jsonl"

    def rebuild(options):
        assert options.filings == catalog
        return {"status": "ok"}

    monkeypatch.setattr(sys, "argv", ["dev03_evidence", "rebuild", "--filings", str(catalog)])
    monkeypatch.setattr(dev03_etl, "rebuild", rebuild)
    assert dev03_evidence.main() == 0
    assert json.loads(capsys.readouterr().out) == {"status": "ok"}
