"""ocx-rdf: convert OCX models to an RDF engineering graph anchored to integrity hashes."""

from __future__ import annotations

import os
import sys
from importlib.resources import files
from pathlib import Path
from typing import Any

import typer
from loguru import logger
from ocx_integrity import IntegrityError, Manifest, build_manifest, load_key, load_manifest
from ocx_integrity.manifest import source_info
from ocx_integrity.salts import KEY_ENV

from ocx_rdf.convert import convert_vessel
from ocx_rdf.errors import ManifestMismatchError
from ocx_rdf.writer import format_for, write_dataset

app = typer.Typer(add_completion=False, help=__doc__)

ONTOLOGY_FILES = ("ocxo.ttl", "ocxf.ttl", "ocxi.ttl")


def configure_logging(level: str = "INFO") -> None:
    logger.remove()
    # diagnose=False: tracebacks must not print local values — the yard key may be among them.
    logger.add(sys.stderr, level=level, diagnose=False)


def _load_vessel(model: Path):
    """Parse the model and build the IR (raises on failure)."""
    from ocx_model_core.builders.factory import get_builder
    from ocx_model_core.parsers.parser import OcxParser

    root = OcxParser().parse(str(model))
    return get_builder(root.schema_version).build(root)


def _fail(code: int, message: str, *args: Any) -> typer.Exit:
    logger.error(message, *args)
    return typer.Exit(code=code)


def _key(path: Path | None) -> bytes:
    try:
        return load_key(path)
    except IntegrityError as exc:
        raise _fail(2, "Bad key: {}", exc) from exc


def _echo(message: str) -> None:
    """Print to stdout; never fail on text the console encoding cannot represent."""
    try:
        typer.echo(message)
    except UnicodeEncodeError:
        typer.echo(message.encode("ascii", "backslashreplace").decode())


@app.command()
def convert(
    model: Path = typer.Argument(
        ..., exists=True, dir_okay=False, readable=True, help="Path to the .3docx model."
    ),
    output: Path = typer.Option(
        ..., "--output", "-o", dir_okay=False, help="Output file (.trig or .nq)."
    ),
    manifest_file: Path | None = typer.Option(
        None, "--manifest", "-m", dir_okay=False, help="Integrity manifest.json (no key needed)."
    ),
    key: Path | None = typer.Option(
        None,
        "--key",
        "-k",
        dir_okay=False,
        help=f"Hex key file (default: ${KEY_ENV}); hashes are recomputed from the model.",
    ),
    fmt: str | None = typer.Option(
        None, "--format", "-f", help="trig or nquads (default: from the output suffix)."
    ),
) -> None:
    """Convert MODEL to RDF. Exit 1 if MODEL does not match the manifest."""
    if manifest_file is not None and key is not None:
        raise _fail(2, "Give either --manifest or --key, not both")
    try:
        out_format = format_for(output, fmt)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--format") from exc

    manifest: Manifest | None = None
    key_bytes: bytes | None = None
    if manifest_file is not None:
        try:
            manifest = load_manifest(manifest_file)
        except (OSError, IntegrityError) as exc:
            raise _fail(2, "Cannot load {}: {}", manifest_file, exc) from exc
    elif key is not None or os.environ.get(KEY_ENV):
        key_bytes = _key(key)

    try:
        vessel = _load_vessel(model)
    except Exception as exc:  # noqa: BLE001 — any parse/build failure is exit 2
        raise _fail(2, "Cannot parse/build {}: {}", model, exc) from exc
    try:
        source = source_info(model, vessel.schema_version)
    except OSError as exc:
        raise _fail(2, "Cannot read {}: {}", model, exc) from exc

    verified = key_bytes is not None
    if key_bytes is not None:
        try:
            manifest = build_manifest(vessel, key_bytes, source=source)
        except IntegrityError as exc:
            raise _fail(2, "Cannot hash {}: {}", model, exc) from exc

    try:
        result = convert_vessel(vessel, source=source, manifest=manifest, verified=verified)
    except ManifestMismatchError as exc:
        raise _fail(1, "{}", exc) from exc
    except IntegrityError as exc:
        raise _fail(2, "Cannot convert {}: {}", model, exc) from exc

    for warning in result.warnings:
        logger.warning(warning)
    try:
        write_dataset(result.dataset, output, out_format)
    except OSError as exc:
        raise _fail(3, "Cannot write {}: {}", output, exc) from exc
    triples = sum(len(graph) for graph in result.dataset.graphs())
    _echo(
        f"RDF written to {output}: revision {result.revision}, "
        f"{triples} triples, {len(result.warnings)} warnings"
    )


@app.command()
def ontology(
    output: Path = typer.Option(
        ..., "--output", "-o", file_okay=False, help="Directory to write the Turtle files to."
    ),
) -> None:
    """Write the ocxo, ocxf and ocxi ontology files."""
    try:
        output.mkdir(parents=True, exist_ok=True)
        for name in ONTOLOGY_FILES:
            (output / name).write_bytes((files("ocx_rdf.ontology") / name).read_bytes())
    except OSError as exc:
        raise _fail(3, "Cannot write to {}: {}", output, exc) from exc
    _echo(f"Ontology written to {output}: {', '.join(ONTOLOGY_FILES)}")


def entrypoint() -> None:
    configure_logging()
    try:
        app()
    except Exception:  # noqa: BLE001 — exit 1 means "model does not match the manifest"
        logger.exception("Unexpected error")
        sys.exit(2)
