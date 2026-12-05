"""OWL classes and properties: what they are in a project, their module, and their axioms in words.

A module's ontology part lives next to its terms (see docs/concepts/file-structure.md):

    <module>/_ontology/<Id>.ttl   one class or property, IRI <ontology.iri><Id>
    <module>/_ontology.ttl        axioms about no single class (owl:AllDisjointClasses, ...)

A class or property says which module it belongs to with rdfs:isDefinedBy <the module's IRI>, as a
term does with skos:inScheme, so tools can place it without knowing where its file was. A class is
linked to the term it models with dcterms:subject: a concept and a class are different resources.
The owl:Ontology header is not stored; it is made from ontology.yaml when publishing.
"""

from __future__ import annotations

import re
import unicodedata

from rdflib import BNode, Graph, Literal, URIRef
from rdflib.collection import Collection
from rdflib.namespace import DCTERMS, OWL, RDF, RDFS, SKOS, XSD

from .config import Config, Module

CLASS_TYPES = (OWL.Class, RDFS.Class)
PROPERTY_KINDS = {OWL.ObjectProperty: "object", OWL.DatatypeProperty: "datatype",
                  OWL.AnnotationProperty: "annotation", RDF.Property: "property"}
KIND_TYPES = {v: k for k, v in PROPERTY_KINDS.items()}
CONCEPT_LINK = DCTERMS.subject  # class -> the term (skos:Concept) it models
MODULE_LINK = RDFS.isDefinedBy  # class or property -> its module

# Datatypes people can name in `termloom add-property --range`, in words.
DATATYPES = {
    "text": XSD.string, "string": XSD.string, "number": XSD.decimal, "decimal": XSD.decimal,
    "integer": XSD.integer, "whole number": XSD.integer, "boolean": XSD.boolean, "yes/no": XSD.boolean,
    "date": XSD.date, "datetime": XSD.dateTime, "date and time": XSD.dateTime, "time": XSD.time,
    "duration": XSD.duration, "uri": XSD.anyURI, "link": XSD.anyURI, "language text": RDF.langString,
}
DATATYPE_NAMES = {XSD.string: "text", XSD.decimal: "number", XSD.integer: "whole number", XSD.boolean: "yes/no",
                  XSD.date: "date", XSD.dateTime: "date and time", XSD.time: "time", XSD.duration: "duration",
                  XSD.anyURI: "link", RDF.langString: "text with a language", XSD.double: "number",
                  XSD.float: "number", XSD.nonNegativeInteger: "whole number", XSD.positiveInteger: "whole number"}


def _words(label: str) -> list[str]:
    text = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode()
    return [w for w in re.split(r"[^A-Za-z0-9]+", text) if w]


def class_id(label: str) -> str:
    """'Pallet jack' -> 'PalletJack' (the usual OWL style for classes)."""
    return "".join(w[:1].upper() + w[1:] for w in _words(label)) or "Thing"


def property_id(label: str) -> str:
    """'has weight' -> 'hasWeight' (the usual OWL style for properties)."""
    words = _words(label)
    if not words:
        return "property"
    return words[0][:1].lower() + words[0][1:] + "".join(w[:1].upper() + w[1:] for w in words[1:])


def in_namespace(config: Config, node) -> bool:
    return isinstance(node, URIRef) and str(node).startswith(config.ontology_ns)


def local_id(config: Config, node) -> str:
    return str(node)[len(config.ontology_ns):] if in_namespace(config, node) else ""


def is_class(g: Graph, s) -> bool:
    return any((s, RDF.type, t) in g for t in CLASS_TYPES)


def property_kind(g: Graph, s) -> str:
    """'object', 'datatype', 'annotation', 'property', or '' for something that isn't a property."""
    for t, kind in PROPERTY_KINDS.items():
        if (s, RDF.type, t) in g:
            return kind
    return ""


def classes(config: Config, g: Graph) -> list[URIRef]:
    """The project's own classes (in the ontology namespace)."""
    return sorted({s for t in CLASS_TYPES for s in g.subjects(RDF.type, t) if in_namespace(config, s)}, key=str)


def properties(config: Config, g: Graph) -> list[URIRef]:
    return sorted({s for t in PROPERTY_KINDS for s in g.subjects(RDF.type, t) if in_namespace(config, s)}, key=str)


def module_of(config: Config, g: Graph, s) -> Module | None:
    """The module a class or property belongs to (rdfs:isDefinedBy), or None."""
    schemes = {URIRef(config.scheme_iri(m.id)): m for m in config.modules}
    found = [schemes[o] for o in g.objects(s, MODULE_LINK) if o in schemes]
    return found[0] if len(found) == 1 else None


def label(g: Graph, node, lang: str) -> str:
    """rdfs:label (or skos:prefLabel) in `lang`, else any, else the IRI's last part."""
    for p in (RDFS.label, SKOS.prefLabel):
        values = [o for o in g.objects(node, p) if isinstance(o, Literal)]
        for wanted in (lang, None, ""):
            for o in values:
                if (o.language or None) == (wanted or None):
                    return str(o)
        if values:
            return str(sorted(values, key=str)[0])
    if node in DATATYPE_NAMES:
        return DATATYPE_NAMES[node]
    s = str(node)
    return s.rsplit("/", 1)[-1].rsplit("#", 1)[-1] or s


def header(config: Config) -> Graph:
    """The owl:Ontology header, made from ontology.yaml (it is not stored in the files)."""
    g = Graph()
    o = URIRef(config.ontology_iri)
    g.add((o, RDF.type, OWL.Ontology))
    g.add((o, DCTERMS.title, Literal(config.ontology.title or f"{config.title} ontology", lang=config.default_language)))
    if config.description:
        g.add((o, DCTERMS.description, Literal(config.description, lang=config.default_language)))
    for iri in config.ontology.imports:
        g.add((o, OWL.imports, URIRef(iri)))
    return g


# -- class expressions in words -----------------------------------------------------------------

def _members(g: Graph, node) -> list:
    try:
        return list(Collection(g, node))
    except Exception:
        return []


def describe(g: Graph, node, lang: str, name=None) -> str:
    """A class expression in plain words: 'has driver: at least one Driver', 'Truck or Van'.
    `name(node)` gives the name of a named class or property (default: its label)."""
    name = name or (lambda n: label(g, n, lang))
    if not isinstance(node, BNode):
        return name(node)

    def sub(n) -> str:
        text = describe(g, n, lang, name)
        return f"({text})" if isinstance(n, BNode) and " " in text and not text.startswith("one of") else text

    for p, joiner in ((OWL.intersectionOf, " and "), (OWL.unionOf, " or ")):
        items = g.value(node, p)
        if items is not None:
            return joiner.join(sub(m) for m in _members(g, items))
    if (c := g.value(node, OWL.complementOf)) is not None:
        return f"not {sub(c)}"
    if (items := g.value(node, OWL.oneOf)) is not None:
        return "one of " + ", ".join(name(m) if isinstance(m, URIRef) else str(m) for m in _members(g, items))
    prop = g.value(node, OWL.onProperty)
    if prop is None:
        return "an unnamed class"
    p = name(prop) if isinstance(prop, URIRef) else "(inverse of " + name(g.value(prop, OWL.inverseOf)) + ")"
    filler = g.value(node, OWL.onClass) or g.value(node, OWL.onDataRange)
    of = f" {sub(filler)}" if filler is not None else ""
    if (c := g.value(node, OWL.someValuesFrom)) is not None:
        return f"{p}: at least one {sub(c)}"
    if (c := g.value(node, OWL.allValuesFrom)) is not None:
        return f"{p}: only {sub(c)}"
    if (v := g.value(node, OWL.hasValue)) is not None:
        return f"{p}: {name(v) if isinstance(v, URIRef) else v}"
    for preds, words in (((OWL.minCardinality, OWL.minQualifiedCardinality), "at least"),
                         ((OWL.maxCardinality, OWL.maxQualifiedCardinality), "at most"),
                         ((OWL.cardinality, OWL.qualifiedCardinality), "exactly")):
        for q in preds:
            if (n := g.value(node, q)) is not None:
                return f"{p}: {words} {n}{of}"
    return f"{p}: (a restriction termloom can't put in words)"


# -- adding classes and properties --------------------------------------------------------------

class OntologyError(Exception):
    pass


def resource_file(config: Config, module: Module, resource_id: str):
    """<module>/_ontology/<Id>.ttl, relative to the project root."""
    from pathlib import Path

    return Path(module.path) / "_ontology" / f"{resource_id}.ttl"


class _Refs:
    """Resolve what people type (an id, a name, prefix:name or an IRI) to a class, property or term."""

    def __init__(self, config: Config, data: Graph):
        self.config, self.data = config, data
        self.prefixes = config.all_prefixes()

    def _iri(self, ref: str) -> URIRef | None:
        ref = ref.strip()
        if ref.startswith(("http://", "https://", "urn:")):
            return URIRef(ref)
        if ":" in ref:
            p, local = ref.split(":", 1)
            if p in self.prefixes:
                return URIRef(self.prefixes[p] + local)
        return None

    def _named(self, candidates: list[URIRef], ref: str, what: str) -> URIRef:
        iri = self._iri(ref)
        if iri is not None:
            return iri
        lang = self.config.default_language
        for c in candidates:
            if local_id(self.config, c) == ref.strip():
                return c
        matches = [c for c in candidates if label(self.data, c, lang).casefold() == ref.strip().casefold()]
        if len(matches) == 1:
            return matches[0]
        raise OntologyError(f"Cannot find a {what} called '{ref}'." if not matches else
                            f"More than one {what} is called '{ref}'; use its id.")

    def cls(self, ref: str) -> URIRef:
        return self._named(classes(self.config, self.data), ref, "class")

    def prop(self, ref: str) -> URIRef:
        return self._named(properties(self.config, self.data), ref, "property")

    def range(self, ref: str):
        """A datatype in words ('number', 'date'), xsd:..., or a class."""
        if ref.strip().lower() in DATATYPES:
            return DATATYPES[ref.strip().lower()]
        return self.cls(ref)

    def term(self, ref: str) -> URIRef:
        from .authoring import AuthoringError, _Resolver

        try:
            return _Resolver(self.config).resolve(ref)
        except AuthoringError as e:
            raise OntologyError(str(e)) from e


def _check_new(config: Config, data: Graph, module: Module, rid: str, iri: URIRef):
    from .config import ID_PATTERN, reserved_id

    if reserved_id(rid) or not ID_PATTERN.fullmatch(rid):
        raise OntologyError(f"The identifier '{rid}' may only contain letters, digits, dashes, dots and "
                            "underscores, and must start with a letter or digit.")
    if (iri, None, None) in data:
        raise OntologyError(f"There is already a class or property '{rid}' ({iri}).")
    clash = next((x for x in [*classes(config, data), *properties(config, data)]
                  if local_id(config, x).casefold() == rid.casefold()), None)
    if clash is not None:
        raise OntologyError(f"There is already '{local_id(config, clash)}', which differs only in upper/lower case; "
                            "on Windows and macOS their files would be the same file.")
    path = config.root / resource_file(config, module, rid)
    if path.exists():
        raise OntologyError(f"{path.relative_to(config.root)} already exists.")
    return path


def _common(config: Config, g: Graph, s: URIRef, module: Module, name: str, definition: str, status: str):
    from .namespaces import ADMS, STATUSES

    lang = config.default_language
    g.add((s, RDFS.label, Literal(name.strip(), lang=lang)))
    if definition:
        g.add((s, SKOS.definition, Literal(definition.strip(), lang=lang)))
    g.add((s, MODULE_LINK, URIRef(config.scheme_iri(module.id))))
    status = (status or "draft").strip().lower()
    if status not in STATUSES:
        raise OntologyError(f"Unknown status '{status}'. Use one of: {', '.join(STATUSES)}.")
    g.add((s, ADMS.status, STATUSES[status]))


def _write(config: Config, g: Graph, path):
    from .turtle import serialize

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(serialize(g, config.all_prefixes(), config.languages), encoding="utf-8")
    return path


def add_class(config: Config, module_id: str, name: str = "", *, id: str = "", definition: str = "",
              subclass_of: list[str] | None = None, term: str = "", status: str = "draft"):
    """Add a class in its own file. With `term`, the class models that term: it gets the term's names
    and definitions (in every language) unless given, and links to it with dcterms:subject."""
    from .project import load_project

    module = config.module(module_id)
    data = load_project(config).data
    refs = _Refs(config, data)
    concept = refs.term(term) if term else None
    if concept is not None and not name:
        name = label(data, concept, config.default_language)
    if not name:
        raise OntologyError("Give the class a name (or the term it models).")
    rid = id or class_id(name)
    s = URIRef(config.class_iri(rid))
    path = _check_new(config, data, module, rid, s)
    g = Graph()
    g.add((s, RDF.type, OWL.Class))
    if concept is not None and not definition:
        for o in data.objects(concept, SKOS.definition):
            g.add((s, SKOS.definition, o))
    _common(config, g, s, module, name, definition, status)
    if concept is not None:
        g.add((s, CONCEPT_LINK, concept))
        for o in data.objects(concept, SKOS.prefLabel):  # translations of the name
            if isinstance(o, Literal) and o.language != config.default_language:
                g.add((s, RDFS.label, o))
    for ref in subclass_of or []:
        g.add((s, RDFS.subClassOf, refs.cls(ref)))
    return _write(config, g, path)


def add_property(config: Config, module_id: str, name: str, *, id: str = "", kind: str = "",
                 definition: str = "", domain: list[str] | None = None, range: str = "",
                 subproperty_of: list[str] | None = None, inverse_of: str = "", status: str = "draft"):
    """Add a property in its own file. `kind`: object (links to things) or datatype (holds a value);
    by default datatype when the range is a datatype, else object."""
    from .project import load_project

    module = config.module(module_id)
    data = load_project(config).data
    refs = _Refs(config, data)
    rng = refs.range(range) if range else None
    is_datatype = rng is not None and (str(rng).startswith(str(XSD)) or rng == RDF.langString)
    kind = kind or ("datatype" if is_datatype else "object")
    if kind not in ("object", "datatype", "annotation"):
        raise OntologyError(f"Unknown kind '{kind}': use object, datatype or annotation.")
    if kind == "object" and is_datatype:
        raise OntologyError(f"An object property links to things, but '{range}' is a datatype; use --kind datatype.")
    if kind == "datatype" and rng is not None and not is_datatype:
        raise OntologyError(f"A datatype property holds a value, but '{range}' is a class; use --kind object.")
    if inverse_of and kind != "object":
        raise OntologyError("Only object properties have an inverse.")
    rid = id or property_id(name)
    s = URIRef(config.class_iri(rid))
    path = _check_new(config, data, module, rid, s)
    g = Graph()
    g.add((s, RDF.type, KIND_TYPES[kind]))
    _common(config, g, s, module, name, definition, status)
    for ref in domain or []:
        g.add((s, RDFS.domain, refs.cls(ref)))
    if rng is not None:
        g.add((s, RDFS.range, rng))
    for ref in subproperty_of or []:
        g.add((s, RDFS.subPropertyOf, refs.prop(ref)))
    if inverse_of:
        g.add((s, OWL.inverseOf, refs.prop(inverse_of)))
    return _write(config, g, path)
