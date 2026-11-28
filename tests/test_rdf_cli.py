"""CLI tests for `ocx-rdf` (synthetic vessel via a patched _load_vessel)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from importlib.resources import files
from types import SimpleNamespace

import ocx_rdf.cli as cli_mod
import pytest
from loguru import logger
from ocx_integrity import build_manifest, save_manifest
from ocx_integrity.salts import KEY_ENV
from ocx_rdf.cli import app
from ocx_rdf.namespaces import OCXI
from rdflib import Dataset, Graph, Literal
from typer.testing import CliRunner

from tests.integrity_fixtures import KEY
from tests.rdf_fixtures import make_rdf_vessel

runner = CliRunner()


def _invoke(*args):
    return runner.invoke(app, [str(a) for a in args])


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.delenv(KEY_ENV, raising=False)
    monkeypatch.setattr(cli_mod, "_load_vessel", lambda model: make_rdf_vessel())
    model = tmp_path / "m.3docx"
    model.write_text("<x/>", encoding="utf-8")
    key = tmp_path / "yard.key"
    key.write_text(KEY.hex() + "\n", encoding="utf-8")
    manifest = tmp_path / "manifest.json"
    save_manifest(build_manifest(make_rdf_vessel(), KEY), manifest)
    return SimpleNamespace(tmp=tmp_path, model=model, key=key, manifest=manifest)


@pytest.fixture
def logged():
    """Loguru records emitted during the test, as ``(level, message)``."""
    records: list[tuple[str, str]] = []
    sink = logger.add(lambda m: records.append((m.record["level"].name, m.record["message"])))
    yield records
    logger.remove(sink)


def _duplicated(model):
    vessel = make_rdf_vessel()
    vessel.stiffeners["ST1"].guidref = vessel.plates["PL1"].guidref
    return vessel


def _graph_sets(path, suffix):
    ds = Dataset()
    ds.parse(data=path.read_text(encoding="utf-8"), format="trig")
    return {str(g.identifier): set(g) for g in ds.graphs() if str(g.identifier).endswith(suffix)}


def _verification(path):
    (triples,) = _graph_sets(path, "/meta").values()
    return [o for _, p, o in triples if p == OCXI.verification]


def test_convert_without_hashes(env):
    out = env.tmp / "plain.trig"
    result = _invoke("convert", env.model, "-o", out)
    assert result.exit_code == 0, result.output
    assert all(_graph_sets(out, "/eng").values())
    assert not _graph_sets(out, "/integrity")
    assert _verification(out) == [Literal("none")]


def test_key_and_manifest_paths_give_the_same_graphs(env):
    by_key, by_manifest = env.tmp / "key.trig", env.tmp / "manifest.trig"
    assert _invoke("convert", env.model, "-o", by_key, "--key", env.key).exit_code == 0
    result = _invoke("convert", env.model, "-o", by_manifest, "--manifest", env.manifest)
    assert result.exit_code == 0, result.output
    for suffix in ("/eng", "/integrity"):
        assert _graph_sets(by_key, suffix) == _graph_sets(by_manifest, suffix)
        assert all(_graph_sets(by_key, suffix).values())
    assert _verification(by_key) == [Literal("key")]
    assert _verification(by_manifest) == [Literal("unverified")]


def test_key_from_environment(env, monkeypatch):
    monkeypatch.setenv(KEY_ENV, KEY.hex())
    out = env.tmp / "env.trig"
    assert _invoke("convert", env.model, "-o", out).exit_code == 0
    assert all(_graph_sets(out, "/integrity").values())
    assert _verification(out) == [Literal("key")]


def test_explicit_manifest_wins_over_the_environment_key(env, monkeypatch):
    monkeypatch.setenv(KEY_ENV, "not even hex")
    out = env.tmp / "out.trig"
    result = _invoke("convert", env.model, "-o", out, "--manifest", env.manifest)
    assert result.exit_code == 0, result.output
    assert _verification(out) == [Literal("unverified")]


def test_nquads_by_suffix(env):
    out = env.tmp / "out.nq"
    assert _invoke("convert", env.model, "-o", out).exit_code == 0
    ds = Dataset()
    ds.parse(data=out.read_text(encoding="utf-8"), format="nquads")
    assert any(True for _ in ds.quads((None, None, None, None)))


def test_summary_counts_the_written_triples(env):
    out = env.tmp / "out.trig"
    result = _invoke("convert", env.model, "-o", out, "--key", env.key)
    assert result.exit_code == 0, result.output
    triples = sum(len(g) for g in _graph_sets(out, "").values())
    assert triples > 0
    assert f", {triples} triples, " in result.output.replace("\n", "")


def test_warnings_are_logged_and_do_not_change_the_exit_code(env, logged):
    out = env.tmp / "out.trig"
    result = _invoke("convert", env.model, "-o", out)
    assert result.exit_code == 0, result.output
    warnings = [message for level, message in logged if level == "WARNING"]
    assert any("have no GUID" in w for w in warnings)
    assert f"{len(warnings)} warnings" in result.output


@pytest.mark.parametrize("use_env", [False, True])
def test_key_is_never_written_anywhere(env, logged, monkeypatch, use_env):
    out = env.tmp / "out.trig"
    if use_env:
        monkeypatch.setenv(KEY_ENV, KEY.hex())
        result = _invoke("convert", env.model, "-o", out)
    else:
        result = _invoke("convert", env.model, "-o", out, "--key", env.key)
    assert result.exit_code == 0, result.output
    assert _verification(out) == [Literal("key")]
    texts = [result.output, out.read_text(encoding="utf-8"), *(message for _, message in logged)]
    assert not any(KEY.hex() in text.lower() for text in texts)


def test_manifest_mismatch_exits_1_and_writes_nothing(env, monkeypatch):
    def edited(model):
        vessel = make_rdf_vessel()
        del vessel.seams["SE1"]
        vessel.panels["P1"].seam_ids.clear()
        vessel.panels["P1"].limited_by.clear()
        return vessel

    monkeypatch.setattr(cli_mod, "_load_vessel", edited)
    out = env.tmp / "out.trig"
    assert _invoke("convert", env.model, "-o", out, "--manifest", env.manifest).exit_code == 1
    assert not out.exists()


def test_cannot_run_exits_2(env, monkeypatch):
    out = env.tmp / "out.trig"
    both = _invoke("convert", env.model, "-o", out, "--key", env.key, "--manifest", env.manifest)
    assert both.exit_code == 2
    bad_key = env.tmp / "bad.key"
    bad_key.write_text("abcd\n", encoding="utf-8")
    assert _invoke("convert", env.model, "-o", out, "--key", bad_key).exit_code == 2
    bad_manifest = env.tmp / "bad.json"
    bad_manifest.write_text("{}", encoding="utf-8")
    assert _invoke("convert", env.model, "-o", out, "--manifest", bad_manifest).exit_code == 2
    assert _invoke("convert", env.model, "-o", out, "--format", "xml").exit_code == 2

    def broken(model):
        raise ValueError("not an OCX file")

    monkeypatch.setattr(cli_mod, "_load_vessel", broken)
    assert _invoke("convert", env.model, "-o", out).exit_code == 2
    assert not out.exists()


def test_bad_environment_key_exits_2(env, monkeypatch):
    monkeypatch.setenv(KEY_ENV, "abcd")
    out = env.tmp / "out.trig"
    assert _invoke("convert", env.model, "-o", out).exit_code == 2
    assert not out.exists()


@pytest.mark.parametrize("with_key", [False, True])
def test_duplicate_part_ids_exit_2_and_write_nothing(env, monkeypatch, with_key):
    monkeypatch.setattr(cli_mod, "_load_vessel", _duplicated)
    out = env.tmp / "out.trig"
    extra = ("--key", env.key) if with_key else ()
    assert _invoke("convert", env.model, "-o", out, *extra).exit_code == 2
    assert not out.exists()


def test_manifest_with_a_shared_part_hash_exits_2(env):
    data = json.loads(env.manifest.read_text(encoding="utf-8"))
    first, second = sorted(data["parts"])[:2]
    data["parts"][second]["part_hash"] = data["parts"][first]["part_hash"]
    env.manifest.write_text(json.dumps(data), encoding="utf-8")
    out = env.tmp / "out.trig"
    assert _invoke("convert", env.model, "-o", out, "--manifest", env.manifest).exit_code == 2
    assert not out.exists()


def test_cannot_write_exits_3(env):
    out = env.tmp / "missing" / "out.trig"
    assert _invoke("convert", env.model, "-o", out).exit_code == 3


def test_ontology_command_writes_the_three_files(tmp_path):
    target = tmp_path / "nested" / "onto"
    result = _invoke("ontology", "-o", target)
    assert result.exit_code == 0, result.output
    assert sorted(p.name for p in target.iterdir()) == ["ocxf.ttl", "ocxi.ttl", "ocxo.ttl"]
    for path in target.iterdir():
        packaged = (files("ocx_rdf.ontology") / path.name).read_bytes()
        assert path.read_bytes() == packaged
        assert len(Graph().parse(path, format="turtle")) > 0


def test_ontology_cannot_write_exits_3(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    assert _invoke("ontology", "-o", blocker / "onto").exit_code == 3
    assert blocker.read_text(encoding="utf-8") == "x"


@pytest.mark.parametrize("args", [[], ["convert"], ["ontology"]])
def test_help_prints_on_an_ascii_only_console(args):
    code = "import sys; from ocx_rdf.cli import entrypoint; sys.argv[0] = 'ocx-rdf'; entrypoint()"
    done = subprocess.run(
        [sys.executable, "-c", code, *args, "--help"],
        env={**os.environ, "PYTHONIOENCODING": "ascii"},
        capture_output=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr.decode("ascii", "replace")
    assert b"Usage: ocx-rdf" in done.stdout
