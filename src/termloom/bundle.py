"""One Turtle file for tools that expect a single file (Protégé, TopBraid, VocBench), and back.

`merge` writes the module files as they are stored (no derived narrower links), so an engineer can
open it in such a tool. `split` puts the edited file back into the term files: only files whose
content changed are rewritten, new terms get a file in their module, and nothing is written when
anything can't be placed. The result is an ordinary change for a pull request."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from rdflib import BNode, Graph, URIRef
from rdflib.namespace import OWL, RDF, SKOS

from .config import Config, Module
from .fmt import prefixes_for
from .project import IGNORED_DIRS
from .turtle import parse_turtle, serialize


class BundleError(Exception):
    pass


def _modules(config: Config, ids: list[str] | None) -> list[Module]:
    return [config.module(m) for m in ids] if ids else list(config.modules)


def _files(config: Config, modules: list[Module]) -> list[Path]:
    out = []
    for m in modules:
        folder = config.root / m.path
        if folder.is_dir():
            out += sorted(folder.rglob("*.ttl"))
    return out


def check_output(config: Config, out: Path) -> None:
    """A merged file inside the project would be read as part of it, doubling every term."""
    root, out = config.root.resolve(), out.resolve()
    if root in out.parents:
        parts = out.relative_to(root).parts[:-1]
        if not any(p in IGNORED_DIRS or p.startswith(".") for p in parts):
            raise BundleError(f"Write the merged file outside the project, or into dist/: inside the project it "
                              f"would be read as part of the vocabulary. ({out})")


def merge(config: Config, modules: list[str] | None = None) -> str:
    g = Graph()
    for path in _files(config, _modules(config, modules)):
        g += parse_turtle(path.read_text(encoding="utf-8"), str(path))
    return serialize(g, prefixes_for(config, g), config.languages)


@dataclass
class SplitResult:
    changed: list[Path] = field(default_factory=list)
    added: list[Path] = field(default_factory=list)
    removed: list[Path] = field(default_factory=list)  # deleted (with allow_delete) or kept (without)
    ignored: list[str] = field(default_factory=list)  # what the editing tool added that is not vocabulary
    problems: list[str] = field(default_factory=list)


def _curie(config: Config, node) -> str:
    s = str(node)
    best = max(((p, ns) for p, ns in config.all_prefixes().items() if s.startswith(ns)), key=lambda x: len(x[1]), default=None)
    return f"{best[0]}:{s[len(best[1]):]}" if best else s


def _closure(g: Graph, subject) -> Graph:
    """A subject's triples, with the blank nodes they lead to."""
    out, todo, seen = Graph(), [subject], set()
    while todo:
        s = todo.pop()
        if s in seen:
            continue
        seen.add(s)
        for p, o in g.predicate_objects(s):
            out.add((s, p, o))
            if isinstance(o, BNode):
                todo.append(o)
    return out


def _normalise(config: Config, g: Graph, result: SplitResult) -> Graph:
    """Undo what ontology tools add: declarations of SKOS's own terms, owl:NamedIndividual types,
    and narrower links (stored as broader); ontology headers are not part of a term file."""
    g = Graph() + g
    base = config.base_iri
    for x, y in list(g.subject_objects(SKOS.narrower)):
        g.remove((x, SKOS.narrower, y))
        g.add((y, SKOS.broader, x))
    for scheme, c in list(g.subject_objects(SKOS.hasTopConcept)):
        g.remove((scheme, SKOS.hasTopConcept, c))
        g.add((c, SKOS.topConceptOf, scheme))
    n = len(list(g.triples((None, RDF.type, OWL.NamedIndividual))))
    if n:
        g.remove((None, RDF.type, OWL.NamedIndividual))
        result.ignored.append(f"{n} 'owl:NamedIndividual' types")
    for s in sorted(set(g.subjects(RDF.type, OWL.Ontology)), key=str):
        result.ignored.append(f"the ontology header {s}")
        g.remove((s, None, None))
    for s in sorted({s for s in g.subjects() if isinstance(s, URIRef) and not str(s).startswith(base)}, key=str):
        result.ignored.append(f"statements about {s}")
        g.remove((s, None, None))
    return g


FORMATS = {".ttl": "turtle", ".owl": "xml", ".rdf": "xml", ".xml": "xml", ".nt": "nt", ".jsonld": "json-ld"}


def read_edited(path: Path) -> Graph:
    """Turtle, RDF/XML (Protégé's default 'RDF/XML Syntax'), N-Triples or JSON-LD, by file extension."""
    fmt = FORMATS.get(path.suffix.lower(), "turtle")
    text = path.read_text(encoding="utf-8")
    try:
        if fmt == "xml" and text.lstrip().startswith("<?xml") and "<Ontology" in text[:2000]:
            raise BundleError("This is OWL/XML, which termloom can't read. In Protégé choose File > Save as > "
                              "'Turtle Syntax' (or 'RDF/XML Syntax').")
        return parse_turtle(text, str(path)) if fmt == "turtle" else Graph().parse(data=text, format=fmt)
    except BundleError:
        raise
    except Exception as e:
        raise BundleError(f"{path.name} can't be read as {fmt}: {str(e).strip().splitlines()[0]}") from e


def split(config: Config, edited: Graph | str, modules: list[str] | None = None, allow_delete: bool = False,
          dry_run: bool = False) -> SplitResult:
    """`edited`: the edited graph, or Turtle text."""
    result = SplitResult()
    if isinstance(edited, str):
        try:
            edited = parse_turtle(edited, "merged file")
        except Exception as e:
            raise BundleError(f"The file can't be read as Turtle: {str(e).strip().splitlines()[0]}") from e
    edited = _normalise(config, edited, result)
    mods = _modules(config, modules)

    # Which subjects live in which file today.
    owner: dict = {}
    current: dict[Path, tuple[str, list]] = {}
    for path in _files(config, mods):
        file_text = path.read_text(encoding="utf-8")
        g = parse_turtle(file_text, str(path))
        named = sorted({s for s in g.subjects() if isinstance(s, URIRef)}, key=str)
        current[path] = (file_text, named)
        for s in named:
            if s in owner:
                result.problems.append(f"{s} is described in two files ({owner[s].relative_to(config.root)} and "
                                       f"{path.relative_to(config.root)}); merge them by hand first.")
            owner[s] = path

    # New subjects: terms go into their module (by skos:inScheme), a module's scheme into its scheme file.
    from .authoring import SCHEME_FILE

    scheme_module = {URIRef(config.scheme_iri(m.id)): m for m in mods}
    other_schemes = {URIRef(config.scheme_iri(m.id)) for m in config.modules} - set(scheme_module)
    new_files: dict[Path, list] = {}
    for s in sorted({s for s in edited.subjects() if isinstance(s, URIRef)} - set(owner), key=str):
        name = _curie(config, s)
        if s in scheme_module:
            path = config.root / scheme_module[s].path / SCHEME_FILE
        elif (s, RDF.type, SKOS.Concept) in edited:
            schemes = set(edited.objects(s, SKOS.inScheme)) | set(edited.objects(s, SKOS.topConceptOf))
            targets = [scheme_module[x] for x in schemes if x in scheme_module]
            if len(targets) != 1:
                where = ("is in another module's scheme; merge and split that module too" if schemes & other_schemes
                         else "needs skos:inScheme with exactly one module's scheme")
                result.problems.append(f"New term {name} {where}.")
                continue
            cid = str(s)[len(config.base_iri):]
            if not cid or "/" in cid or "#" in cid:
                result.problems.append(f"New term {name}: its IRI must be {config.base_iri}<identifier>.")
                continue
            path = config.root / targets[0].term_file(cid)
        else:
            result.problems.append(f"{name} is neither a term (skos:Concept) nor a module's scheme, so it has no "
                                   "file to go into. Remove it, or add it to a file by hand.")
            continue
        new_files.setdefault(path, []).append(s)
    reachable = set()
    for s in set(owner) | {s for subs in new_files.values() for s in subs}:
        reachable |= {x for x in _closure(edited, s).subjects()}
    for b in {s for s in edited.subjects() if isinstance(s, BNode)} - reachable:
        result.problems.append(f"A blank node ({', '.join(sorted(edited.qname(p) for p in set(edited.predicates(b))))}) "
                               "is not attached to any term.")
    for path, subjects in new_files.items():
        if path.exists() and path not in current:
            result.problems.append(f"{path.relative_to(config.root)} already exists but is not part of this merge.")

    # Case clashes among new and existing ids (the same file on Windows and macOS).
    from .authoring import _case_clash

    known = [str(s)[len(config.base_iri):] for s in owner if str(s).startswith(config.base_iri)]
    for path, subjects in new_files.items():
        for s in subjects:
            cid = str(s)[len(config.base_iri):]
            other = _case_clash(cid, known)
            if other:
                result.problems.append(f"New term '{cid}' differs from '{other}' only in upper/lower case.")
            known.append(cid)
    if result.problems:
        return result

    # The new content of every file.
    writes: dict[Path, str] = {}
    for path, (old_text, named) in current.items():
        g = Graph()
        for s in named + new_files.get(path, []):
            g += _closure(edited, s)
        if len(g) == 0:
            result.removed.append(path)
            continue
        new_text = serialize(g, prefixes_for(config, g), config.languages)
        if new_text != old_text:
            writes[path] = new_text
            result.changed.append(path)
    for path, subjects in new_files.items():
        if path in current:
            continue
        g = Graph()
        for s in subjects:
            g += _closure(edited, s)
        writes[path] = serialize(g, prefixes_for(config, g), config.languages)
        result.added.append(path)
    if dry_run:
        return result
    for path, content in writes.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    if allow_delete:
        for path in result.removed:
            path.unlink()
    return result
