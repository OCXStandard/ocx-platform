"""CLI tests for `ocx-rdf` (synthetic vessel via a patched _load_vessel)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from importlib.resources import files
from pathlib import Path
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


def _graphs(path):
    """Every named graph of the TriG file as ``{name: set of triples}``."""
    ds = Dataset()
    ds.parse(data=path.read_text(encoding="utf-8"), format="trig")
    return {str(g.identifier): set(g) for g in ds.graphs()}


def _graph(path, suffix):
    """Triples of the one named graph ending in ``suffix``; it must exist and be non-empty."""
    found = {name: triples for name, triples in _graphs(path).items() if name.endswith(suffix)}
    assert len(found) == 1, f"expected one {suffix} graph, found {sorted(found)}"
    (triples,) = found.values()
    assert triples, f"the {suffix} graph is empty"
    return triples


def _verification(path):
    return [o for _, p, o in _graph(path, "/meta") if p == OCXI.verification]


REPO_ROOT = Path(__file__).resolve().parent.parent
ENTRYPOINT = (
    "import sys; import ocx_rdf.cli as c; from tests.rdf_fixtures import make_rdf_vessel; "
    "c._load_vessel = lambda model: make_rdf_vessel(); {patch}"
    "sys.argv[0] = 'ocx-rdf'; c.entrypoint()"
)


# Variables that make loguru (CI+GITHUB_ACTIONS, PYCHARM_HOSTED, TERM on
# Windows, e.g. under a git hook) or typer/rich force ANSI colour output.
_COLOUR_FORCING_ENV = ("GITHUB_ACTIONS", "FORCE_COLOR", "PY_COLORS", "TTY_COMPATIBLE",
                       "PYCHARM_HOSTED", "TERM")


def _plain_env(overrides):
    """os.environ without the CI variables that make loguru/rich emit ANSI codes."""
    env = {k: v for k, v in os.environ.items() if k not in _COLOUR_FORCING_ENV}
    return {**env, "NO_COLOR": "1", **overrides}


def _entrypoint(*args, patch="", encoding="utf-8", extra_env=None):
    """Run the real console entrypoint in a subprocess (synthetic vessel)."""
    return subprocess.run(
        [sys.executable, "-c", ENTRYPOINT.format(patch=patch), *(str(a) for a in args)],
        env=_plain_env({"PYTHONIOENCODING": encoding, KEY_ENV: "", **(extra_env or {})}),
        cwd=REPO_ROOT,
        capture_output=True,
        check=False,
    )


def test_convert_without_hashes(env):
    out = env.tmp / "plain.trig"
    result = _invoke("convert", env.model, "-o", out)
    assert result.exit_code == 0, result.output
    assert _graph(out, "/eng")
    assert not [name for name in _graphs(out) if name.endswith("/integrity")]
    assert _verification(out) == [Literal("none")]


def test_key_and_manifest_paths_give_the_same_graphs(env):
    by_key, by_manifest = env.tmp / "key.trig", env.tmp / "manifest.trig"
    assert _invoke("convert", env.model, "-o", by_key, "--key", env.key).exit_code == 0
    result = _invoke("convert", env.model, "-o", by_manifest, "--manifest", env.manifest)
    assert result.exit_code == 0, result.output
    for suffix in ("/eng", "/integrity"):
        assert _graph(by_key, suffix) == _graph(by_manifest, suffix)
    assert _verification(by_key) == [Literal("key")]
    assert _verification(by_manifest) == [Literal("unverified")]


def test_key_from_environment(env, monkeypatch):
    monkeypatch.setenv(KEY_ENV, KEY.hex())
    out = env.tmp / "env.trig"
    assert _invoke("convert", env.model, "-o", out).exit_code == 0
    assert _graph(out, "/integrity")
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
    triples = sum(len(g) for g in _graphs(out).values())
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


def test_bad_key_is_reported_before_the_model_is_parsed(env, monkeypatch, logged):
    calls = []

    def broken(model):
        calls.append(model)
        raise ValueError("not an OCX file")

    monkeypatch.setattr(cli_mod, "_load_vessel", broken)
    bad_key = env.tmp / "bad.key"
    bad_key.write_text("abcd\n", encoding="utf-8")
    result = _invoke("convert", env.model, "-o", env.tmp / "out.trig", "--key", bad_key)
    assert result.exit_code == 2
    assert calls == []
    errors = [message for level, message in logged if level == "ERROR"]
    assert len(errors) == 1 and errors[0].startswith("Bad key: ")


def test_unreadable_model_after_parse_exits_2(env, monkeypatch, logged):
    def unreadable(model, schema_version):
        raise PermissionError("locked")

    monkeypatch.setattr(cli_mod, "source_info", unreadable)
    out = env.tmp / "out.trig"
    assert _invoke("convert", env.model, "-o", out).exit_code == 2
    assert any(m.startswith("Cannot read ") for level, m in logged if level == "ERROR")
    assert not out.exists()


def test_unexpected_error_exits_2_with_a_traceback(env):
    out = env.tmp / "out.trig"
    patch = "c.convert_vessel = lambda *a, **k: (_ for _ in ()).throw(TypeError('boom')); "
    done = _entrypoint("convert", env.model, "-o", out, patch=patch)
    stderr = done.stderr.decode("utf-8", "replace")
    assert done.returncode == 2, stderr
    assert "Unexpected error" in stderr
    assert "Traceback (most recent call last)" in stderr and "TypeError: boom" in stderr
    assert not out.exists()


@pytest.mark.parametrize("use_env", [False, True])
def test_unexpected_error_traceback_does_not_print_the_key(env, use_env):
    out = env.tmp / "out.trig"
    patch = (
        "import ocx_integrity.manifest as m; "
        "m.derive_salt = lambda key, part_id, aspect: (_ for _ in ()).throw(TypeError('boom')); "
    )
    args = ("convert", env.model, "-o", out)
    if use_env:
        done = _entrypoint(*args, patch=patch, extra_env={KEY_ENV: KEY.hex()})
    else:
        done = _entrypoint(*args, "--key", env.key, patch=patch)
    stderr = done.stderr.decode("utf-8", "replace")
    assert done.returncode == 2, stderr
    assert "Unexpected error" in stderr
    assert "Traceback (most recent call last)" in stderr and "TypeError: boom" in stderr
    assert "build_manifest" in stderr
    secrets = (KEY.hex(), repr(KEY), repr(KEY[:8])[2:-1])
    for text in (stderr, done.stdout.decode("utf-8", "replace")):
        assert not [secret for secret in secrets if secret in text]
        assert KEY.hex() not in text.lower()
    assert not out.exists()


def test_exit_codes_through_the_entrypoint(env):
    other = make_rdf_vessel()
    del other.seams["SE1"]
    other.panels["P1"].seam_ids.clear()
    other.panels["P1"].limited_by.clear()
    stale = env.tmp / "stale.json"
    save_manifest(build_manifest(other, KEY), stale)
    out = env.tmp / "out.trig"
    convert = ("convert", env.model, "-o")
    cases = {
        0: [(*convert, out, "--key", env.key), ("ontology", "-o", env.tmp / "onto"), ("--help",)],
        1: [(*convert, env.tmp / "one.trig", "--manifest", stale)],
        2: [
            (*convert, env.tmp / "two.trig", "--key", env.key, "--manifest", env.manifest),
            (*convert, env.tmp / "two.trig", "--format", "xml"),
            ("convert",),
        ],
        3: [(*convert, env.tmp / "missing" / "out.trig")],
    }
    for code, runs in cases.items():
        for args in runs:
            done = _entrypoint(*args)
            assert done.returncode == code, (args, done.stderr.decode("utf-8", "replace"))
            assert b"Unexpected error" not in done.stderr
    assert out.exists()
    assert not (env.tmp / "one.trig").exists() and not (env.tmp / "two.trig").exists()


def test_summary_survives_a_path_the_console_cannot_encode(env):
    out = env.tmp / "s\u0142o\u0144.trig"
    onto = env.tmp / "s\u0142o\u0144"
    for args in (("convert", env.model, "-o", out), ("ontology", "-o", onto)):
        done = _entrypoint(*args, encoding="cp1252")
        assert done.returncode == 0, done.stderr.decode("cp1252", "replace")
        assert b"Traceback" not in done.stderr
        assert b"s\\u0142o\\u0144" in done.stdout
    assert _graph(out, "/eng")
    assert (onto / "ocxo.ttl").exists()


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
        env=_plain_env({"PYTHONIOENCODING": "ascii"}),
        capture_output=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr.decode("ascii", "replace")
    assert b"Usage: ocx-rdf" in done.stdout
