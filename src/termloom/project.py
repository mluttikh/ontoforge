"""Loading an ontology project from disk (or from a Git revision)."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import RDF, SKOS

from .config import Config
from .namespaces import ADMS, STATUS_NAMES
from .turtle import file_prefixes, parse_turtle

IGNORED_DIRS = {".git", "dist", "node_modules", ".venv", "__pycache__"}


@dataclass
class ParseError:
    path: Path
    message: str


@dataclass
class LoadedProject:
    config: Config
    data: Graph  # vocabulary / ontology content
    shapes: Graph  # SHACL shapes
    files: dict[Path, Graph] = field(default_factory=dict)
    subject_files: dict[URIRef, list[Path]] = field(default_factory=dict)
    errors: list[ParseError] = field(default_factory=list)
    prefixes: dict[str, str] = field(default_factory=dict)
    external: Graph = field(default_factory=Graph)  # ontologies used read-only (external/), not part of `data`
    texts: dict[Path, str] = field(default_factory=dict)  # the Turtle of `files`, for the checks engine
    external_texts: dict[Path, str] = field(default_factory=dict)
    engine_results: dict | None = None  # what the checks engine found (engine.analyze), once per project

    # -- helpers used by validation, site and diff ---------------------------
    def label(self, node, lang: str | None = None) -> str:
        graph = self.data
        if len(self.external) and not _named(self.data, node) and _named(self.external, node):
            graph = self.external
        return label_of(graph, node, lang or self.config.default_language)

    def curie(self, node) -> str:
        s = str(node)
        best = None
        for p, ns in self.prefixes.items():
            if s.startswith(ns) and (best is None or len(ns) > len(best[1])):
                best = (p, ns)
        return f"{best[0]}:{s[len(best[1]):]}" if best else s

    def describe(self, node) -> str:
        """'Label (prefix:id)' for messages."""
        lbl = self.label(node)
        cur = self.curie(node)
        return f"{lbl} ({cur})" if lbl != cur else cur

    def concepts(self) -> list[URIRef]:
        return sorted({s for s in self.data.subjects(RDF.type, SKOS.Concept) if isinstance(s, URIRef)}, key=str)

    def file_of(self, subject: URIRef) -> Path | None:
        files = self.subject_files.get(subject)
        return files[0] if files else None


def _named(graph: Graph, node) -> bool:
    from rdflib.namespace import DCTERMS, RDFS

    return any(True for p in (SKOS.prefLabel, RDFS.label, DCTERMS.title) for _ in graph.objects(node, p))


def label_of(graph: Graph, node, lang: str = "en") -> str:
    labels = list(graph.objects(node, SKOS.prefLabel))
    if not labels:
        from rdflib.namespace import DCTERMS, RDFS

        labels = list(graph.objects(node, RDFS.label)) + list(graph.objects(node, DCTERMS.title))
    if labels:
        for wanted in (lang, None, ""):
            for lit in labels:
                if isinstance(lit, Literal) and (lit.language or None) == (wanted or None):
                    return str(lit)
        return str(sorted(labels, key=str)[0])
    s = str(node)
    return s.rsplit("/", 1)[-1].rsplit("#", 1)[-1] or s


def status_of(graph: Graph, node) -> str:
    st = graph.value(node, ADMS.status)
    return STATUS_NAMES.get(st, "") if st is not None else ""


def iter_ttl_files(root: Path) -> list[Path]:
    out = []
    for path in sorted(root.rglob("*.ttl")):
        rel = path.relative_to(root)
        if any(part in IGNORED_DIRS or part.startswith(".") for part in rel.parts[:-1]):
            continue
        out.append(path)
    return out


def is_shape_file(config: Config, path: Path) -> bool:
    rel = path.resolve().relative_to(config.root.resolve())
    return any(rel.parts and rel.parts[0] == s.strip("/").split("/")[0] for s in config.shapes)


def load_texts(config: Config, texts: dict[Path, str]) -> LoadedProject:
    data, shapes = Graph(), Graph()
    prefixes = config.all_prefixes()
    project = LoadedProject(config=config, data=data, shapes=shapes, prefixes=prefixes)
    from .pipeline import example_files

    examples = example_files(config)  # example data of competency questions: not part of the vocabulary
    from .external import files as external_files

    external = set(external_files(config))
    for path, text in sorted(texts.items()):
        if Path(path).resolve() in examples:
            continue
        if Path(path).resolve() in external:  # used read-only, not part of the vocabulary
            try:
                project.external += parse_turtle(text, str(path))
                project.external_texts[path] = text
            except Exception as exc:
                project.errors.append(ParseError(path, _short_error(exc)))
            continue
        try:
            g = parse_turtle(text, str(path))
        except Exception as exc:  # rdflib raises several exception types
            project.errors.append(ParseError(path, _short_error(exc)))
            continue
        project.files[path] = g
        project.texts[path] = text
        for p, ns in file_prefixes(g).items():
            if p not in prefixes and ns not in prefixes.values():
                prefixes[p] = ns
        target = shapes if is_shape_file(config, path) else data
        for t in g:
            target.add(t)
        if target is data:
            for s in set(g.subjects()):
                if isinstance(s, URIRef):
                    project.subject_files.setdefault(s, []).append(path)
    return project


def load_project(config: Config) -> LoadedProject:
    texts = {p: p.read_text(encoding="utf-8") for p in iter_ttl_files(config.root)}
    return load_texts(config, texts)


def load_project_at_revision(config: Config, rev: str) -> LoadedProject:
    """Load the project as it was at a Git revision (for diffs)."""
    root = config.root.resolve()
    top = Path(_git(root, "rev-parse", "--show-toplevel").strip())
    rel_root = root.relative_to(top)
    listing = _git(top, "ls-tree", "-r", "--name-only", rev, "--", str(rel_root) if str(rel_root) != "." else ".")
    texts = {}
    for name in listing.splitlines():
        if not name.endswith(".ttl"):
            continue
        path = top / name
        rel = path.relative_to(root)
        if any(part in IGNORED_DIRS or part.startswith(".") for part in rel.parts[:-1]):
            continue
        texts[path] = _git(top, "show", f"{rev}:{name}")
    return load_texts(config, texts)


def _git(cwd: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def _short_error(exc: Exception) -> str:
    text = str(exc).strip().splitlines()
    return text[0] if text else exc.__class__.__name__
