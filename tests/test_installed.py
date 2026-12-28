"""Exercise the installed entry point, including its failure boundary."""

import json
import subprocess
import sys
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import pytest

from openxfoundry import __main__ as cli
from openxfoundry.corpus import collect
from openxfoundry.loader import DATA, Invalid


def invoke(*args, raw=b""):
    return subprocess.run(
        [sys.executable, "-m", "openxfoundry", *args],
        input=raw,
        capture_output=True,
        check=False,
    )


@pytest.mark.parametrize("variant", ["permit", "constrain"])
def test_replay_from_file_or_stdin(variant, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    raw = (DATA / f"cases/C05/{variant}.input.json").read_bytes()
    path = tmp_path / "input.json"
    path.write_bytes(raw)
    expected = json.loads((DATA / f"cases/C05/{variant}.expected.json").read_bytes())
    for result in (
        invoke("--input", path.name, "--compare"),
        invoke("--input", "-", raw=raw),
    ):
        assert result.returncode == 0 and not result.stderr
        assert json.loads(result.stdout) == dict(expected, kind="report")


def test_invalid_input_does_not_echo():
    data, _ = next(collect("C05"))
    data["initial"] = {"marker": "sensitive"}
    for raw in (b'{"x":"sensitive","x":1}', json.dumps(data).encode(), b"\xff"):
        result = invoke("--input", "-", raw=raw)
        assert result.returncode == 2 and not result.stdout
        assert result.stderr == b"Invalid replay input or reader unavailable\n"


def test_no_fallback_or_partial_evidence(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    data, expected = next(collect("C05"))
    data["case"] = "sensitive"
    path = tmp_path / "input.json"
    path.write_text(json.dumps(data))
    monkeypatch.setattr(cli, "independent", lambda _: dict(expected, kind="report"))
    assert cli.main(["--input", path.name, "--compare"]) == 1
    captured = capsys.readouterr()
    assert not captured.out and captured.err == "Reader disagreement\n"
    assert cli.main(["--input", "missing.json"]) == 2
    assert cli.main(["--case", ""]) == 2


def test_replay_has_no_cross_request_state():
    data, expected = next(collect("C05"))
    for _ in range(2):
        assert cli.replay(json.dumps(data)) == dict(expected, kind="report")
    bad = deepcopy(data)
    bad["schema_version"] = "unsupported"
    with pytest.raises(Invalid):
        cli.replay(json.dumps(bad))


def test_extraction_inventory():
    root = Path(__file__).resolve().parents[1]
    provenance = json.loads((root / "provenance.json").read_bytes())
    paths = set()
    for row in provenance["files"]:
        path = root / row["destination"]
        assert path.is_file() and not path.is_symlink() and root in path.resolve().parents
        assert path not in paths
        paths.add(path)
        if not row["adapted"]:
            assert sha256(path.read_bytes()).hexdigest() == row["sha256"]
    assert set((root / "src/openxfoundry/data").rglob("*.json")) <= paths


@pytest.mark.parametrize("loss", ["variant", "step"])
def test_complete_comparison_rejects_partial_inventory(loss, monkeypatch):
    from openxfoundry import compare

    pairs = list(collect())
    if loss == "variant":
        pairs = [
            pair for pair in pairs
            if pair[0]["variant"] in {"permit", "constrain"}
        ]
    else:
        data, expected = next(pair for pair in pairs if len(pair[1]["steps"]) > 1)
        data["events"].pop()
        expected["steps"].pop()
    assert len({data["case"] for data, _ in pairs}) == 40
    monkeypatch.setattr(compare, "collect", lambda _: iter(pairs))
    with pytest.raises(compare.Difference, match="coverage mismatch"):
        compare.evaluate(both=False)


def test_input_stays_under_working_directory(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    child = tmp_path / "inputs"
    child.mkdir()
    path = child / "safe.json"
    path.write_bytes(b"{}")
    (tmp_path / "link.json").symlink_to(path)
    assert cli.read_input("inputs/safe.json") == b"{}"
    for name in (str(path), "../safe.json", "link.json", "/dev/null", "secret.env"):
        with pytest.raises(Invalid):
            cli.read_input(name)
