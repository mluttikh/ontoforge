"""Human-readable change summaries ("Added *Parcel* under *Shipping unit*")."""

from __future__ import annotations

from dataclasses import dataclass, field

from rdflib import BNode, Literal, URIRef
from rdflib.namespace import RDF, SKOS

from .namespaces import STATUS_NAMES
from .project import LoadedProject

FIELD_NAMES = {
    SKOS.prefLabel: "name",
    SKOS.altLabel: "synonym",
    SKOS.hiddenLabel: "hidden synonym",
    SKOS.definition: "definition",
    SKOS.scopeNote: "scope note",
    SKOS.example: "example",
    SKOS.broader: "broader term",
    SKOS.related: "related term",
    SKOS.inScheme: "module",
    SKOS.topConceptOf: "top term of",
    SKOS.exactMatch: "exact match",
    SKOS.closeMatch: "close match",
}


@dataclass
class SubjectChange:
    subject: URIRef
    kind: str  # added | removed | changed
    added: dict = field(default_factory=dict)  # predicate -> set(objects)
    removed: dict = field(default_factory=dict)


def _snapshot(project: LoadedProject) -> dict[URIRef, dict]:
    snap: dict[URIRef, dict] = {}
    for s, p, o in project.data:
        if isinstance(s, URIRef) and not isinstance(o, BNode):
            snap.setdefault(s, {}).setdefault(p, set()).add(o)
    return snap


def compute_changes(base: LoadedProject, head: LoadedProject) -> list[SubjectChange]:
    a, b = _snapshot(base), _snapshot(head)
    changes = []
    for s in sorted(set(a) | set(b), key=str):
        if s not in a:
            changes.append(SubjectChange(s, "added", added=b[s]))
        elif s not in b:
            changes.append(SubjectChange(s, "removed", removed=a[s]))
        else:
            added, removed = {}, {}
            for p in set(a[s]) | set(b[s]):
                plus = b[s].get(p, set()) - a[s].get(p, set())
                minus = a[s].get(p, set()) - b[s].get(p, set())
                if plus:
                    added[p] = plus
                if minus:
                    removed[p] = minus
            if added or removed:
                changes.append(SubjectChange(s, "changed", added, removed))
    return changes


def render_markdown(base: LoadedProject, head: LoadedProject, changes: list[SubjectChange]) -> str:
    def show(project, o) -> str:
        if isinstance(o, Literal):
            return f"\"{o}\"" + (f" ({o.language})" if o.language else "")
        if o in STATUS_NAMES:
            return STATUS_NAMES[o]
        if (o, None, None) in project.data:
            return f"*{project.label(o)}*"
        return f"`{project.curie(o)}`"

    def field_name(project, p) -> str:
        return FIELD_NAMES.get(p) or ("status" if str(p).endswith("#status") else project.curie(p))

    def kind_of(project, s) -> str:
        types = set(project.data.objects(s, RDF.type))
        if SKOS.ConceptScheme in types:
            return "module"
        if SKOS.Concept in types:
            return "term"
        return "resource"

    sections = {"added": [], "changed": [], "removed": []}
    for ch in changes:
        project = base if ch.kind == "removed" else head
        name = f"**{project.label(ch.subject)}** (`{project.curie(ch.subject)}`)"
        kind = kind_of(project, ch.subject)
        if ch.kind == "added":
            parents = [show(head, o) for o in ch.added.get(SKOS.broader, set())]
            where = f" under {', '.join(sorted(parents))}" if parents else ""
            defs = [o for o in ch.added.get(SKOS.definition, set()) if o.language in (None, head.config.default_language)]
            text = f"- New {kind} {name}{where}"
            if defs:
                text += f"\n  > {defs[0]}"
            sections["added"].append(text)
        elif ch.kind == "removed":
            sections["removed"].append(f"- Removed {kind} {name}")
        else:
            lines = [f"- {name}"]
            for p in sorted(set(ch.added) | set(ch.removed), key=lambda p: field_name(head, p)):
                fname = field_name(head, p)
                old = sorted(show(base, o) for o in ch.removed.get(p, set()))
                new = sorted(show(head, o) for o in ch.added.get(p, set()))
                if old and new:
                    lines.append(f"  - {fname}: {', '.join(old)} → {', '.join(new)}")
                elif new:
                    lines.append(f"  - added {fname}: {', '.join(new)}")
                else:
                    lines.append(f"  - removed {fname}: {', '.join(old)}")
            sections["changed"].append("\n".join(lines))

    if not any(sections.values()):
        return "### Ontology changes\n\nNo changes to the content (formatting only)."
    out = ["### Ontology changes", ""]
    titles = {"added": "Added", "changed": "Changed", "removed": "Removed"}
    for key in ("added", "changed", "removed"):
        if sections[key]:
            out.append(f"#### {titles[key]} ({len(sections[key])})")
            out.extend(sections[key])
            out.append("")
    return "\n".join(out).rstrip() + "\n"
