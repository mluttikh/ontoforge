"""Classes that can never have members, found without a reasoner.

A light check for the mistakes people make by hand: a class that is a kind of two classes that never
overlap, counts that contradict each other (also through rules inherited from broader classes, and
properties with at most one value), "only X" next to "at least one Y" where X and Y never overlap, and a
rule whose class can never be a value of the property. A full OWL reasoner finds more; this finds the
common cases, fast, everywhere (validate, and the editor while you type, in src/termloom/editor/ontology.js,
which follows the same steps).
"""

from __future__ import annotations

from dataclasses import dataclass

from rdflib import BNode, Graph, Literal, URIRef
from rdflib.collection import Collection
from rdflib.namespace import OWL, RDF, RDFS

MIN_PREDICATES = (OWL.minCardinality, OWL.minQualifiedCardinality)
MAX_PREDICATES = (OWL.maxCardinality, OWL.maxQualifiedCardinality)
EXACT_PREDICATES = (OWL.cardinality, OWL.qualifiedCardinality)


@dataclass(frozen=True)
class Rule:
    """A restriction in a class's rdfs:subClassOf, on a named property."""

    owner: URIRef  # the class whose rule it is (the class itself, or a broader class)
    prop: URIRef
    kind: str  # some, only, min, max
    n: int  # for min and max
    filler: URIRef | None  # a named class, or None (anything)


def _members(g: Graph, node) -> list:
    try:
        return list(Collection(g, node))
    except Exception:
        return []


def _int(value) -> int | None:
    try:
        return int(str(value)) if isinstance(value, Literal) else None
    except ValueError:
        return None


class Classes:
    """The named class hierarchy, disjointness and rules of a graph."""

    def __init__(self, g: Graph):
        self.g = g
        self.parents: dict = {}
        for c, p in g.subject_objects(RDFS.subClassOf):
            if isinstance(c, URIRef) and isinstance(p, URIRef):
                self.parents.setdefault(c, set()).add(p)
        for a, b in g.subject_objects(OWL.equivalentClass):
            if isinstance(a, URIRef) and isinstance(b, URIRef):
                self.parents.setdefault(a, set()).add(b)
                self.parents.setdefault(b, set()).add(a)
        for whole, m in g.subject_objects(OWL.disjointUnionOf):  # each part is a kind of the whole
            for part in _members(g, m):
                if isinstance(whole, URIRef) and isinstance(part, URIRef):
                    self.parents.setdefault(part, set()).add(whole)
        self.disjoint: set[frozenset] = set()
        for a, b in g.subject_objects(OWL.disjointWith):
            if isinstance(a, URIRef) and isinstance(b, URIRef) and a != b:
                self.disjoint.add(frozenset((a, b)))
        groups = [_members(g, m) for x in g.subjects(RDF.type, OWL.AllDisjointClasses)
                  for m in g.objects(x, OWL.members)]
        groups += [_members(g, m) for m in g.objects(None, OWL.disjointUnionOf)]
        for group in groups:
            named = [x for x in group if isinstance(x, URIRef)]
            for i, a in enumerate(named):
                for b in named[i + 1:]:
                    if a != b:
                        self.disjoint.add(frozenset((a, b)))
        self.one_value = {p for p in g.subjects(RDF.type, OWL.FunctionalProperty) if isinstance(p, URIRef)}
        self.ranges = {p: r for p, r in g.subject_objects(RDFS.range) if isinstance(r, URIRef)}

    def up(self, c) -> list:
        """`c` and its broader classes, nearest first."""
        out, todo = [c], [c]
        while todo:
            for p in sorted(self.parents.get(todo.pop(0), ()), key=str):
                if p not in out:
                    out.append(p)
                    todo.append(p)
        return out

    def never_overlap(self, a, b) -> tuple | None:
        """The pair of disjoint classes that keeps members of `a` from being members of `b`, if any."""
        for x in self.up(a):
            for y in self.up(b):
                if frozenset((x, y)) in self.disjoint:
                    return x, y
        return None

    def rules(self, c) -> list[Rule]:
        out = []
        for owner in self.up(c):
            for r in self.g.objects(owner, RDFS.subClassOf):
                if not isinstance(r, BNode):
                    continue
                prop = self.g.value(r, OWL.onProperty)
                if not isinstance(prop, URIRef):
                    continue
                on_class = self.g.value(r, OWL.onClass)
                filler = on_class if isinstance(on_class, URIRef) else None
                if isinstance(x := self.g.value(r, OWL.someValuesFrom), URIRef):
                    out.append(Rule(owner, prop, "some", 1, x))
                if isinstance(x := self.g.value(r, OWL.allValuesFrom), URIRef):
                    out.append(Rule(owner, prop, "only", 0, x))
                for preds, kinds in ((MIN_PREDICATES, ("min",)), (MAX_PREDICATES, ("max",)),
                                     (EXACT_PREDICATES, ("min", "max"))):
                    for q in preds:
                        n = _int(self.g.value(r, q))
                        if n is not None:
                            out += [Rule(owner, prop, k, n, filler) for k in kinds]
        return out


@dataclass
class Problem:
    cls: URIRef
    text: str  # after the class's name: "can never have members: ..."


def find(g: Graph, classes: list[URIRef], name) -> list[Problem]:
    """Problems of `classes` (the project's own). `name(node)` gives a class's or property's name.
    A class is reported once, for the first reason found; its narrower classes are not reported again."""
    k = Classes(g)
    found: dict = {}
    for c in classes:
        text = _why(k, c, name)
        if text:
            found[c] = text
    out = []
    for c in sorted(found, key=str):
        if not any(p in found for p in k.up(c)[1:]):  # the cause is here, not in a broader class
            out.append(Problem(c, "can never have members: " + found[c]))
    return out


def _from(rule: Rule, c, name) -> str:
    return "" if rule.owner == c else f" (from {name(rule.owner)})"


def _why(k: Classes, c, name) -> str:
    up = k.up(c)
    for i, a in enumerate(up):
        for b in up[i + 1:]:
            if frozenset((a, b)) in k.disjoint:
                if a == c:
                    return f"it is a kind of {name(b)}, and also declared never to overlap with it."
                return f"it is a kind of {name(a)} and of {name(b)}, which never overlap."
    rules = k.rules(c)
    for prop in sorted({r.prop for r in rules}, key=str):
        mine = [r for r in rules if r.prop == prop]
        p = name(prop)
        # At least m values, against at most n (of any kind, or of the same class).
        lowers = [r for r in mine if r.kind in ("min", "some")]
        for lo in lowers:
            of = f" {name(lo.filler)}" if lo.filler is not None else ""
            if prop in k.one_value and lo.n > 1:
                return f"{p} must have at least {lo.n}{of}{_from(lo, c, name)}, but {p} has only one value."
            for hi in mine:
                if hi.kind == "max" and (hi.filler is None or hi.filler == lo.filler) and lo.n > hi.n:
                    return f"{p} must have at least {lo.n}{of}{_from(lo, c, name)}, and at most {hi.n}{_from(hi, c, name)}."
        # Only X, but at least one Y, where X and Y never overlap.
        for only in (r for r in mine if r.kind == "only"):
            for lo in lowers:
                if lo.filler is not None and lo.n > 0 and k.never_overlap(only.filler, lo.filler):
                    return (f"every {p} must be a {name(only.filler)}{_from(only, c, name)}, but it must have at "
                            f"least one {name(lo.filler)}{_from(lo, c, name)}, and those never overlap.")
        # At least one Y, but the property's values are always R, and R and Y never overlap.
        rng = k.ranges.get(prop)
        if rng is not None:
            for lo in lowers:
                if lo.filler is not None and lo.n > 0 and k.never_overlap(rng, lo.filler):
                    return (f"it must have at least one {name(lo.filler)} as {p}{_from(lo, c, name)}, but the values "
                            f"of {p} are always a {name(rng)}, and those never overlap.")
    return ""
