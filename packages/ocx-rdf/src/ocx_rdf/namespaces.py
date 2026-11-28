"""Namespaces and base IRIs used by the mapper and the ontology files."""

from __future__ import annotations

from rdflib import Namespace

OCXO = Namespace("https://w3id.org/ocx/onto#")
OCXF = Namespace("https://w3id.org/ocx/function#")
OCXI = Namespace("https://w3id.org/ocx/integrity#")

MODEL_BASE = "https://w3id.org/ocx/model/"
STATE_BASE = "https://w3id.org/ocx/state/sha256/"

ONTOLOGY_VERSION = "0.1.0"

PREFIXES = {"ocxo": OCXO, "ocxf": OCXF, "ocxi": OCXI}