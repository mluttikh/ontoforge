"""Validation: parse errors, SHACL shapes and SKOS quality rules, in plain language."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

from rdflib import BNode, Graph, Literal, URIRef
from rdflib.namespace import RDF, RDFS, SKOS, XSD

from .namespaces import SH
from .pipeline import MANY_TOP_TERMS, stage_checks
from .project import LoadedProject

ERROR, WARNING, INFO = "error", "warning", "info"
_SEVERITY = {SH.Violation: ERROR, SH.Warning: WARNING, SH.Info: INFO}


# Every rule `validate` can report: rule id -> (severity, what it means, how to fix it). The
# documentation's rule reference is generated from this, and a test checks it is complete.
RULES: dict[str, tuple[str, str, str]] = {
    "syntax": ("error", "A file can't be read as Turtle.",
               "Fix the line the message names. `termloom fmt` then rewrites the file neatly."),
    "shape": ("error or warning", "A term breaks one of the SHACL rules in `shapes/`; the rule's own message says "
              "which (for example a missing definition or status).",
              "Add or correct what the message names."),
    "reasoner": ("error", "Reported by `termloom reason`, not `validate`: the OWL reasoner found a class that can "
                 "never have members, or a contradiction in the ontology and its individuals. The message gives "
                 "the reasons, the statements that together cause it.",
                 "Change or remove one of the statements the message lists; usually the newest one is the mistake."),
    "one-name-per-language": ("error", "A term has more than one preferred name in the same language.",
                              "Keep one name; make the others synonyms (`skos:altLabel`)."),
    "synonym-equals-name": ("error", "A synonym is the same as the term's own name.", "Remove the synonym."),
    "duplicate-name": ("error", "Two terms in the same module have the same name in the same language.",
                       "Rename one, or merge them and deprecate the other."),
    "unknown-broader": ("error", "A term's broader term doesn't exist.", "Point to an existing term, or remove the link."),
    "unknown-related": ("error", "A term's related term doesn't exist.", "Point to an existing term, or remove the link."),
    "unknown-module": ("error", "A term belongs to a module (`skos:inScheme`) that isn't in `ontology.yaml`.",
                       "Use an existing module, or add the module with `termloom add-module`."),
    "hierarchy-loop": ("error", "Broader links form a loop, so a term is (indirectly) broader than itself.",
                       "Remove one of the broader links in the loop the message lists."),
    "missing-scheme": ("error", "A module in `ontology.yaml` has no `_scheme.ttl` file.",
                       "Run `termloom add-module <id>`, or create the file."),
    "case-clash": ("error", "Two identifiers or file names differ only in upper/lower case; on Windows and macOS "
                   "they would be the same file.", "Rename one of them."),
    "review-campaign": ("error", "A file in `reviews/` names unknown terms, modules or statuses, or has an invalid date.",
                        "Correct the file the message names."),
    "crowded-folder": ("warning, error above 1,000", "A folder holds 800 or more files; GitHub shows at most 1,000 "
                       "per folder.", "Run `termloom layout <module> by-letter`, or split the module."),
    "file-location": ("warning", "A term file isn't where its module's layout puts it.",
                      "Run `termloom layout <module> <layout>` to move the files, or change the layout setting."),
    "orphan": ("warning", "A term has no broader term and isn't marked as a top term, so it is missing from the tree.",
               "Give it a broader term, or make it a top term (`skos:topConceptOf`)."),
    "top-with-broader": ("warning", "A term is marked as a top term but also has a broader term.",
                         "Remove one of the two."),
    "foreign-iri": ("warning", "A term's identifier doesn't start with the project's `base_iri`.",
                    "Use an identifier under `base_iri`, or check `base_iri` in `ontology.yaml`."),
    "related-and-broader": ("warning", "Two terms are both related and in the same branch of the hierarchy, which "
                            "SKOS doesn't allow.", "Keep either the related link or the hierarchy."),
    "split-definition": ("warning", "One term is described in more than one file.", "Keep one file per term."),
    "wrong-folder": ("warning", "A term, class, property or individual is stored in one module's folder but belongs to "
                     "another module.", "Move the file (`termloom tidy` does), or correct `skos:inScheme` or `rdfs:isDefinedBy`."),
    "class-name": ("error", "A class or property has no name (`rdfs:label`, or `skos:prefLabel`) in the default language.",
                   "Add an `rdfs:label`."),
    "class-definition": ("warning", "A class or property has no definition (`skos:definition` or `rdfs:comment`).",
                         "Add a definition: for a class, what every member of it is."),
    "class-module": ("error", "A class or property doesn't say which module it belongs to.",
                     "Add `rdfs:isDefinedBy` with the module's IRI (`termloom add-class` and `add-property` do)."),
    "unknown-class": ("error", "A class or property refers to a class of this ontology that doesn't exist (as "
                      "superclass, domain, range or in a restriction).",
                      "Add the class with `termloom add-class`, or correct the reference."),
    "unknown-property": ("error", "A class or property refers to a property of this ontology that doesn't exist.",
                         "Add the property with `termloom add-property`, or correct the reference."),
    "unknown-term": ("error", "A class models a term (`dcterms:subject`) that doesn't exist.",
                     "Point to an existing term, or remove the link."),
    "property-axioms": ("error", "A property's characteristics or links contradict each other, or break the rules "
                        "that OWL reasoners need: always and never to itself, the same as and never together with "
                        "one property, or a property that follows from a chain and has at most one value, "
                        "identifies, is never both ways or never to itself.",
                        "Remove the characteristic or link that is wrong."),
    "range-kind": ("error", "An object property has a datatype as its range, or a datatype property a class.",
                   "Change the kind of property, or the range."),
    "class-loop": ("error", "Subclass links form a loop, so a class is (indirectly) a subclass of itself.",
                   "Remove one of the subclass links in the loop; for classes that mean the same, use "
                   "`owl:equivalentClass`."),
    "unsatisfiable-class": ("error", "A class can never have members: it is a kind of two classes that never "
                            "overlap, or its rules (also those of its broader classes) contradict each other.",
                            "Read the explanation, then remove the subclass link, the disjointness or the rule "
                            "that is wrong."),
    "duplicate-class-name": ("warning", "Two classes, or two properties, in the same module have the same name.",
                             "Rename one, or merge them."),
    "concept-as-class": ("warning", "A resource is both a term (`skos:Concept`) and a class or property.",
                         "Keep them apart: `termloom add-class --term <id>` makes a class that is linked to the term."),
    "unknown-external": ("warning", "A class or property refers to a class or property of an external ontology "
                         "(`external` in `ontology.yaml`) that it doesn't have, often a typo.",
                         "Check the name, for example in the editor, which offers the external ontology's classes."),
    "class-namespace": ("warning", "A class or property has an identifier under `base_iri` but outside the "
                        "ontology's namespace (`ontology.iri`).", "Give it an identifier in the ontology's namespace."),
    "individual-name": ("error", "An individual has no name (`rdfs:label`) in the default language.",
                        "Add an `rdfs:label`."),
    "individual-type": ("error", "An individual isn't said to be a member of any class.",
                        "Add its class (`a acmeo:Carrier`); `termloom add-individual --type` does."),
    "individual-module": ("error", "An individual doesn't say which module it belongs to.",
                          "Add `rdfs:isDefinedBy` with the module's IRI (`termloom add-individual` does)."),
    "individual-value": ("error", "An individual has a value that doesn't fit its property: text for a relationship, "
                         "a link for a value property, a value that isn't of the property's kind (such as \"abc\" "
                         "for a number), or a link to an individual that doesn't exist.",
                         "Correct the value, or the property."),
    "individual-classes": ("error", "An individual is a member of two classes that never overlap, or of a class that "
                           "can never have members.", "Remove one of the classes, or correct the classes."),
    "individual-same": ("error", "An individual is said to be both the same as another (`owl:sameAs`) and different "
                        "from it (`owl:differentFrom`).", "Remove one of the two."),
    "individual-fit": ("warning", "An individual uses a property that is meant for another class (its `rdfs:domain`), "
                       "or links to something that isn't of the class the property links to (its `rdfs:range`). A "
                       "reasoner would conclude that it is a member of that class too, which is rarely meant.",
                       "Use another property, or add the class to the individual if it really is one."),
    "ontology-header": ("warning", "A file contains an `owl:Ontology` header.",
                        "Remove it: termloom makes the header from `ontology` in `ontology.yaml` when publishing."),
    # Checks that depend on the module's stage (pipeline.py); see Concepts > The ontology pipeline.
    "circular-definition": ("warning", "A term's definition uses the term's own name, so it explains nothing to "
                            "someone who doesn't know it yet.",
                            "Say what kind of thing it is and what sets it apart, in other words."),
    "compound-name": ("info", "A term's name contains *and*, *or* or */*, which often means it covers two things.",
                      "If it does, make two terms; if it is one thing, ignore this."),
    "synonym-is-other-term": ("warning", "A term's synonym is the name of another term in the module, so people "
                              "can't tell which one is meant.", "Remove the synonym, or merge the two terms."),
    "single-narrower": ("info", "From the *taxonomy* stage: a term has exactly one narrower term.",
                        "Check whether the two really differ, or whether other kinds are missing."),
    "many-top-terms": ("info", f"From the *taxonomy* stage: a module has more than {MANY_TOP_TERMS} top terms.",
                       "Group them under a few broader terms, so the tree is easier to use."),
    "missing-translation": ("warning", "From the *thesaurus* stage: a term has no name, or no definition, in one "
                            "of the project's languages.", "Add the translation, in the editor or the term's file."),
    "property-domain-range": ("warning", "From the *ontology* stage: a property doesn't say which classes it is "
                              "used for (`rdfs:domain`) or what its value is (`rdfs:range`).",
                              "Add both; they are what make the property usable in data."),
    "competency-question": ("error or warning", "A competency question in `questions/<module>.yaml` is malformed or "
                            "its query fails (error), or the ontology doesn't answer it as expected (warning).",
                            "Fix the question, or change the ontology or example data until it answers it."),
}


@dataclass
class Issue:
    severity: str
    rule: str
    message: str
    focus: str = ""
    file: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def validate(project: LoadedProject) -> list[Issue]:
    issues: list[Issue] = []
    root = project.config.root

    def rel(path: Path | None) -> str:
        if path is None:
            return ""
        try:
            return str(path.resolve().relative_to(root.resolve()))
        except ValueError:
            return str(path)

    def add(severity: str, rule: str, node, text: str) -> None:
        focus = str(node) if node is not None else ""
        where = project.file_of(node) if isinstance(node, URIRef) else None
        subject = project.describe(node) if node is not None else ""
        message = f"{subject}: {text}" if subject else text
        issues.append(Issue(severity, rule, message, focus, rel(where)))

    for err in project.errors:
        issues.append(Issue(ERROR, "syntax", f"The file could not be read: {err.message}", "", rel(err.path)))

    _shacl(project, add)
    _skos_checks(project, add)
    _structure_checks(project, add)
    _owl_checks(project, add)
    _individual_checks(project, add)
    stage_checks(project, add)
    _case_checks(project, issues, rel)
    _layout_checks(project, issues, rel)
    from .reviews import load_campaigns

    for problem in load_campaigns(project)[1]:
        issues.append(Issue(ERROR, "review-campaign", f"Review campaign {problem.file}: {problem.message}", "", problem.file))

    order = {ERROR: 0, WARNING: 1, INFO: 2}
    issues.sort(key=lambda i: (order[i.severity], i.file, i.message))
    return issues


# -- upper and lower case ----------------------------------------------------
CASE_EXPLANATION = ("On Windows and macOS these are the same file name, so one would overwrite the other "
                    "when the repository is checked out. Rename one of them.")
ID_CASE_EXPLANATION = ("That confuses people and tools, and on Windows and macOS their files and web pages "
                       "(c/<identifier>.html) count as the same file, so one would overwrite the other. Rename one of them.")


def _case_checks(project: LoadedProject, issues: list, rel) -> None:
    """Identifiers and file names that differ only in upper/lower case.

    IRIs are case-sensitive, but the default file systems of Windows and macOS are not: a checkout
    with both Pallet.ttl and pallet.ttl silently loses one of them."""
    base = project.config.base_iri
    reported: set = set()
    from .ontology import classes, local_id, properties

    by_id: dict[tuple, list] = defaultdict(list)  # per namespace: terms, and the ontology's classes and properties
    for c in project.concepts():
        s = str(c)
        if s.startswith(base):
            by_id[("term", s[len(base):].casefold())].append(c)
    cfg, g = project.config, project.data
    for r in {*classes(cfg, g), *properties(cfg, g)}:
        by_id[("ontology", local_id(cfg, r).casefold())].append(r)
    for group in by_id.values():
        if len(group) > 1:
            group = sorted(group, key=str)
            names = " and ".join(f"{project.curie(c)} ({project.label(c)})" for c in group)
            files = [p for c in group for p in project.subject_files.get(c, [])]
            reported.update(files)
            issues.append(Issue(ERROR, "case-clash", f"The identifiers {names} differ only in upper/lower case. "
                                f"{ID_CASE_EXPLANATION}", str(group[0]), rel(files[0] if files else None)))
    by_path: dict[str, list] = defaultdict(list)
    for path in [*project.files, *(e.path for e in project.errors)]:
        by_path[rel(path).casefold()].append(path)
    for group in by_path.values():
        if len(group) > 1 and not set(group) <= reported:
            names = " and ".join(sorted(rel(p) for p in group))
            issues.append(Issue(ERROR, "case-clash", f"The files {names} differ only in upper/lower case. "
                                f"{CASE_EXPLANATION}", "", rel(sorted(group)[0])))


def _layout_checks(project: LoadedProject, issues: list, rel) -> None:
    from .config import LAYOUTS
    from .layout import GITHUB_FOLDER_LIMIT, crowded_folders, planned_moves

    cfg = project.config
    for folder, n in crowded_folders(cfg):
        module = next((m for m in cfg.modules if (cfg.root / m.path) in (folder, *folder.parents)), None)
        hint = (f"Run 'termloom layout {module.id} by-letter' to put the terms in sub-folders by first letter."
                if module and module.layout == "flat" else "Split the module into smaller modules.")
        issues.append(Issue(ERROR if n > GITHUB_FOLDER_LIMIT else WARNING, "crowded-folder",
                            f"This folder holds {n} files; GitHub shows at most {GITHUB_FOLDER_LIMIT} files per folder, "
                            f"and the website's editor can't list more. {hint}", "", rel(folder)))
    for module in cfg.modules:
        moves = planned_moves(cfg, module, project.files)
        if not moves:
            continue
        other = next((x for x in LAYOUTS if x != module.layout), "")
        fix = (f"Run 'termloom layout {module.id} {module.layout}' to move the files, or "
               f"'termloom layout {module.id} {other}' if the module should use that layout instead.")
        if len(moves) == 1:
            issues.append(Issue(WARNING, "file-location", f"This term belongs in {rel(moves[0].target)} (the module's "
                                f"layout is '{module.layout}'). {fix}", "", rel(moves[0].source)))
        else:
            examples = ", ".join(rel(m.source) for m in moves[:3])
            issues.append(Issue(WARNING, "file-location", f"{len(moves)} files of module '{module.id}' are not where "
                                f"its layout '{module.layout}' puts them (for example {examples}). {fix}",
                                "", rel(cfg.root / module.path)))


# -- SHACL ------------------------------------------------------------------
def _shacl_results(data: Graph, shapes: Graph, ont: Graph | None = None):
    """(focus, severity, message, path) for every SHACL result, each once."""
    from pyshacl import validate as shacl_validate

    from .turtle import keep_literals

    _, report, _ = shacl_validate(data, shacl_graph=shapes, ont_graph=ont, inference="none", allow_warnings=True,
                                  advanced=True)
    keep_literals()  # pyshacl switches rdflib back to rewriting literals
    seen = set()
    for result in report.subjects(RDF.type, SH.ValidationResult):
        focus = report.value(result, SH.focusNode)
        severity = _SEVERITY.get(report.value(result, SH.resultSeverity), ERROR)
        msgs = [str(m) for m in report.objects(result, SH.resultMessage)]
        path = report.value(result, SH.resultPath)
        if (str(focus), tuple(msgs), str(path)) in seen:
            continue
        seen.add((str(focus), tuple(msgs), str(path)))
        yield focus, severity, msgs[0] if msgs else "", path


def _shacl(project: LoadedProject, add) -> None:
    if len(project.shapes) == 0:
        return
    seen = set()
    for focus, severity, text, path in _shacl_results(project.data, project.shapes):
        text = text or f"does not meet the rule for {project.curie(path) if path else 'this term'}"
        if (str(focus), text) not in seen:
            seen.add((str(focus), text))
            add(severity, "shape", focus, text)


def check_data(project: LoadedProject, paths: list[Path]) -> list[Issue]:
    """Data files (Turtle, JSON-LD, N-Triples, ...) against the SHACL rules: the classes' checks on data. The
    ontology and the vocabulary are mixed in, so sh:class knows the class hierarchy and what the individuals
    are. Only problems with things a data file describes are reported, not those of the vocabulary itself."""
    from rdflib.util import guess_format

    issues: list[Issue] = []
    for path in paths:
        where = str(path)
        g = Graph()
        try:
            g.parse(path, format=guess_format(str(path)) or "turtle")
        except Exception as e:  # noqa: BLE001 - any parser error is the file's problem
            issues.append(Issue(ERROR, "syntax", f"The file could not be read: {e}", "", where))
            continue
        if len(project.shapes) == 0:
            continue
        described = set(g.subjects())

        def name(node) -> str:
            label = g.value(node, RDFS.label) or g.value(node, SKOS.prefLabel)
            short = project.curie(node) if isinstance(node, URIRef) else "a thing without a name"
            return f"{label} ({short})" if label else short

        for focus, severity, text, rpath in _shacl_results(g, project.shapes, project.data):
            if focus not in described:
                continue
            text = text or f"does not meet the rule for {project.curie(rpath) if rpath else 'it'}"
            issues.append(Issue(severity, "shape", f"{name(focus)}: {text}", str(focus), where))
    return issues


# -- SKOS quality rules -------------------------------------------------------
def _skos_checks(project: LoadedProject, add) -> None:
    g: Graph = project.data
    concepts = set(project.concepts())
    schemes = {s for s in g.subjects(RDF.type, SKOS.ConceptScheme)}
    base = project.config.base_iri

    # One preferred label per language; labels must not clash.
    by_scheme_label: dict[tuple, list] = defaultdict(list)
    for c in concepts:
        per_lang: dict[str, list[str]] = defaultdict(list)
        for lit in g.objects(c, SKOS.prefLabel):
            if isinstance(lit, Literal):
                per_lang[lit.language or ""].append(str(lit))
        for lang, labels in per_lang.items():
            if len(labels) > 1:
                add("error", "one-name-per-language", c,
                    f"has {len(labels)} preferred names in '{lang or 'no language'}': {', '.join(sorted(labels))}. Keep one and make the others synonyms.")
            for scheme in g.objects(c, SKOS.inScheme):
                for label in labels:
                    by_scheme_label[(scheme, lang, label.strip().lower())].append(c)
        pref = {(l.language, str(l).strip().lower()) for l in g.objects(c, SKOS.prefLabel) if isinstance(l, Literal)}
        for alt in g.objects(c, SKOS.altLabel):
            if isinstance(alt, Literal) and (alt.language, str(alt).strip().lower()) in pref:
                add("error", "synonym-equals-name", c, f"has '{alt}' both as its name and as a synonym.")

    for (scheme, lang, label), members in by_scheme_label.items():
        if len(set(members)) > 1:
            names = ", ".join(sorted(project.curie(m) for m in set(members)))
            add("error", "duplicate-name", scheme,
                f"the name '{label}' ({lang or 'no language'}) is used by more than one term: {names}.")

    # Hierarchy: links must resolve, no cycles, no top-less orphans.
    for c in concepts:
        for b in g.objects(c, SKOS.broader):
            if b not in concepts:
                add("error", "unknown-broader", c, f"has a broader term that does not exist: {project.curie(b)}.")
        for r in g.objects(c, SKOS.related):
            if r not in concepts:
                add("error", "unknown-related", c, f"has a related term that does not exist: {project.curie(r)}.")
        for s in g.objects(c, SKOS.inScheme):
            if s not in schemes:
                add("error", "unknown-module", c, f"belongs to a module that does not exist: {project.curie(s)}.")
        has_broader = any(True for _ in g.objects(c, SKOS.broader))
        is_top = any(True for _ in g.objects(c, SKOS.topConceptOf))
        if not has_broader and not is_top:
            add("warning", "orphan", c, "has no broader term and is not marked as a top term, so it does not appear in the tree.")
        if has_broader and is_top:
            add("warning", "top-with-broader", c, "is marked as a top term but also has a broader term.")
        if not str(c).startswith(base):
            add("warning", "foreign-iri", c, f"has an identifier outside this project's base ({base}).")

    for cycle in _broader_cycles(g, concepts):
        path = " → ".join(project.label(c) for c in cycle + [cycle[0]])
        add("error", "hierarchy-loop", cycle[0], f"is part of a loop in the hierarchy: {path}.")

    # Related terms must not also be ancestors (SKOS integrity).
    ancestors = {c: _ancestors(g, c) for c in concepts}
    for c in concepts:
        for r in g.objects(c, SKOS.related):
            if r in ancestors.get(c, set()) or c in ancestors.get(r, set()):
                add("warning", "related-and-broader", c,
                    f"is both related to and in the same branch as {project.label(r)}; use one or the other.")


def _ancestors(g: Graph, c) -> set:
    seen, stack = set(), list(g.objects(c, SKOS.broader))
    while stack:
        n = stack.pop()
        if n in seen or n == c:
            continue
        seen.add(n)
        stack.extend(g.objects(n, SKOS.broader))
    return seen


def _broader_cycles(g: Graph, concepts: set) -> list[list]:
    cycles, state = [], {}
    reported: set[frozenset] = set()

    def visit(node, path):
        state[node] = 1
        path.append(node)
        for nxt in g.objects(node, SKOS.broader):
            if nxt not in concepts:
                continue
            if state.get(nxt) == 1:
                cycle = path[path.index(nxt):]
                key = frozenset(cycle)
                if key not in reported:
                    reported.add(key)
                    cycles.append(list(cycle))
            elif nxt not in state:
                visit(nxt, path)
        path.pop()
        state[node] = 2

    for c in sorted(concepts, key=str):
        if c not in state:
            visit(c, [])
    return cycles


# -- project structure ----------------------------------------------------------
def _structure_checks(project: LoadedProject, add) -> None:
    cfg = project.config
    for c in project.concepts():
        files = project.subject_files.get(c, [])
        if len(files) > 1:
            names = ", ".join(sorted(str(f.relative_to(cfg.root)) for f in files))
            add("warning", "split-definition", c, f"is described in more than one file ({names}); keep one file per term.")
        if files:
            module = cfg.module_for_path(files[0])
            if module:
                expected = URIRef(cfg.scheme_iri(module.id))
                if expected not in set(project.data.objects(c, SKOS.inScheme)):
                    add("warning", "wrong-folder", c, f"is stored in the '{module.title}' folder but is not part of that module.")
    for m in cfg.modules:
        if (URIRef(cfg.scheme_iri(m.id)), RDF.type, SKOS.ConceptScheme) not in project.data:
            issue_text = f"Module '{m.id}' has no concept scheme file. Run 'termloom add-module {m.id}' or create {m.path}/_scheme.ttl."
            add("error", "missing-scheme", None, issue_text)


# -- OWL classes and properties ---------------------------------------------------
def _named_owner(g, node):
    """The named subject a blank node belongs to (through restrictions and lists), or None."""
    seen = set()
    while isinstance(node, BNode) and node not in seen:
        seen.add(node)
        node = next(iter(g.subjects(None, node)), None)
    return node


def _owl_checks(project: LoadedProject, add) -> None:
    from rdflib.collection import Collection
    from rdflib.namespace import OWL

    from .ontology import (CONCEPT_LINK, MODULE_LINK, PROPERTY_KINDS, classes, in_namespace, is_class, properties,
                           property_kind)

    cfg, g = project.config, project.data
    lang = cfg.default_language
    own_classes, own_props = set(classes(cfg, g)), set(properties(cfg, g))
    schemes = {URIRef(cfg.scheme_iri(m.id)): m for m in cfg.modules}

    def has_text(s, *preds) -> bool:
        return any(isinstance(o, Literal) and o.language in (lang, None) for p in preds for o in g.objects(s, p))

    for s in sorted(own_classes | own_props, key=str):
        what = "class" if s in own_classes else "property"
        if not has_text(s, RDFS.label, SKOS.prefLabel):
            add("error", "class-name", s, f"is a {what} without a name (rdfs:label) in '{lang}'.")
        if not has_text(s, SKOS.definition, RDFS.comment):
            add("warning", "class-definition", s, f"is a {what} without a definition yet.")
        mods = [schemes[o] for o in g.objects(s, MODULE_LINK) if o in schemes]
        if len(mods) != 1:
            example = f", e.g. {project.curie(next(iter(schemes)))}" if schemes else ""
            add("error", "class-module", s, f"is a {what} that needs exactly one module: rdfs:isDefinedBy with the "
                f"module's IRI{example}.")
        files = project.subject_files.get(s, [])
        if len(files) > 1:
            names = ", ".join(sorted(str(f.relative_to(cfg.root)) for f in files))
            add("warning", "split-definition", s, f"is described in more than one file ({names}).")
        if files and len(mods) == 1:
            folder = cfg.module_for_path(files[0])
            if folder is not None and folder != mods[0]:
                add("warning", "wrong-folder", s, f"is stored in the '{folder.title}' folder but belongs to "
                    f"'{mods[0].title}'.")
    # Links to classes, properties and terms that don't exist.
    class_preds = (RDFS.subClassOf, OWL.equivalentClass, OWL.disjointWith, OWL.someValuesFrom, OWL.allValuesFrom,
                   OWL.onClass, OWL.complementOf, RDFS.domain)
    list_preds = (OWL.unionOf, OWL.intersectionOf, OWL.disjointUnionOf)
    prop_preds = (OWL.onProperty, RDFS.subPropertyOf, OWL.inverseOf, OWL.equivalentProperty, OWL.propertyDisjointWith)
    reported: set = set()

    ext_known = {s for s in project.external.subjects() if isinstance(s, URIRef)}

    def external_missing(owner, o) -> None:
        e = cfg.external_for(str(o)) if isinstance(o, URIRef) else None
        if e is not None and o not in ext_known and (owner, o) not in reported:
            reported.add((owner, o))
            add("warning", "unknown-external", owner, f"refers to {project.curie(o)}, which {e.title} doesn't have.")

    def missing(owner, o, what):
        if (owner, o) not in reported:
            reported.add((owner, o))
            text = f"refers to a {what} that does not exist: {project.curie(o)}."
            if what == "class":
                add("error", "unknown-class", owner, text)
            else:
                add("error", "unknown-property", owner, text)

    for s, p, o in g:
        owner = _named_owner(g, s)
        if owner is None:
            continue
        if p in class_preds + prop_preds + (RDFS.range,):
            external_missing(owner, o)
        elif p in (OWL.propertyChainAxiom, OWL.hasKey) and isinstance(o, BNode):
            for m in Collection(g, o):
                external_missing(owner, m)
                if in_namespace(cfg, m) and m not in own_props:
                    missing(owner, m, "property")
        elif p in list_preds and isinstance(o, BNode):
            for m in Collection(g, o):
                external_missing(owner, m)
        if p in class_preds and in_namespace(cfg, o) and o not in own_classes:
            missing(owner, o, "class")
        elif p == RDFS.range and in_namespace(cfg, o) and o not in own_classes:
            missing(owner, o, "class")
        elif p in prop_preds and in_namespace(cfg, o) and o not in own_props:
            missing(owner, o, "property")
        elif p in list_preds and isinstance(o, BNode):
            for m in Collection(g, o):
                if in_namespace(cfg, m) and m not in own_classes:
                    missing(owner, m, "class")
        elif p == CONCEPT_LINK and is_class(g, s) and isinstance(o, URIRef) and not in_namespace(cfg, o) \
                and str(o).startswith(cfg.base_iri) and (o, RDF.type, SKOS.Concept) not in g:
            add("error", "unknown-term", owner, f"models a term that does not exist: {project.curie(o)}.")
    # Characteristics and links of a property that contradict each other, or that OWL 2 reasoners can't use.
    for s in sorted(own_props, key=str):
        types = set(g.objects(s, RDF.type))
        if {OWL.ReflexiveProperty, OWL.IrreflexiveProperty} <= types:
            add("error", "property-axioms", s, "is both always and never to itself (reflexive and irreflexive).")
        if {OWL.ReflexiveProperty, OWL.AsymmetricProperty} <= types:
            add("error", "property-axioms", s, "is always to itself and never both ways: everything has it to itself "
                "both ways.")
        for o in sorted(set(g.objects(s, OWL.equivalentProperty)) & set(g.objects(s, OWL.propertyDisjointWith)), key=str):
            add("error", "property-axioms", s, f"is both the same as {project.curie(o)} and never together with it.")
        if s in set(g.objects(s, OWL.propertyDisjointWith)):
            add("error", "property-axioms", s, "is never together with itself.")
        simple = {OWL.FunctionalProperty: "has at most one value", OWL.InverseFunctionalProperty: "identifies",
                  OWL.AsymmetricProperty: "is never both ways", OWL.IrreflexiveProperty: "is never to itself"}
        if (s, OWL.propertyChainAxiom, None) in g and types & set(simple):
            said = " and ".join(w for t, w in simple.items() if t in types)
            add("error", "property-axioms", s, f"follows from a chain and {said}, which OWL reasoners can't handle "
                "together. Remove the chain or the characteristic.")
    # A property's range must fit its kind.
    for s in sorted(own_props, key=str):
        kind = property_kind(g, s)
        for r in g.objects(s, RDFS.range):
            datatype = str(r).startswith(str(XSD)) or r == RDF.langString or (r, RDF.type, RDFS.Datatype) in g
            if kind == "object" and datatype:
                add("error", "range-kind", s, f"links to things (an object property), but its range "
                    f"{project.curie(r)} is a datatype. Make it a datatype property, or choose a class.")
            elif kind == "datatype" and (r in own_classes or is_class(g, r)):
                add("error", "range-kind", s, f"holds a value (a datatype property), but its range "
                    f"{project.label(r)} is a class. Make it an object property, or choose a datatype.")
    # Loops in the class hierarchy.
    parents = {c: [o for o in g.objects(c, RDFS.subClassOf) if o in own_classes] for c in own_classes}
    done: set = set()
    for start in sorted(own_classes, key=str):
        path, node = [], start
        while node is not None and node not in done:
            if node in path:
                loop = path[path.index(node):]
                if start == min(loop, key=str):
                    names = " → ".join(project.label(x) for x in [*loop, node])
                    add("error", "class-loop", start, f"is part of a loop of subclasses: {names}.")
                break
            path.append(node)
            node = parents[node][0] if parents.get(node) else None
        done.add(start)
    # Same name twice in a module.
    seen: dict = {}
    for s in sorted(own_classes | own_props, key=str):
        name = next((str(o).strip().casefold() for o in g.objects(s, RDFS.label)
                     if isinstance(o, Literal) and o.language in (lang, None)), "")
        key = (tuple(sorted(map(str, g.objects(s, MODULE_LINK)))), s in own_classes, name)
        if name and key in seen:
            add("warning", "duplicate-class-name", s, f"has the same name as {project.curie(seen[key])} in the same "
                "module.")
        seen.setdefault(key, s)
    # Things termloom keeps apart, or makes itself.
    for s in sorted({s for t in (OWL.Class, RDFS.Class, *PROPERTY_KINDS) for s in g.subjects(RDF.type, t)
                     if isinstance(s, URIRef)}, key=str):
        if (s, RDF.type, SKOS.Concept) in g:
            add("warning", "concept-as-class", s, "is both a term (skos:Concept) and a class or property. Keep them "
                "apart: add a class with 'termloom add-class --term <id>', which links it to the term.")
        elif str(s).startswith(cfg.base_iri) and not in_namespace(cfg, s):
            add("warning", "class-namespace", s, f"is a class or property outside the ontology's namespace "
                f"({cfg.ontology_ns}), where termloom keeps them apart from the terms.")
    from .consistency import find

    for problem in find(g, sorted(own_classes, key=str), project.label):
        add("error", "unsatisfiable-class", problem.cls, problem.text)
    for s in sorted(set(g.subjects(RDF.type, OWL.Ontology)), key=str):
        add("warning", "ontology-header", s, "is an ontology header (owl:Ontology) in the files. termloom makes the "
            "header from 'ontology' in ontology.yaml when publishing; set the title and imports there and remove it.")


# -- individuals ------------------------------------------------------------------
def _individual_checks(project: LoadedProject, add) -> None:
    """Individuals: named, typed, in a module, with values that fit their properties. The editor makes the
    same checks while you type (check() for individuals in editor/ontology.js)."""
    from rdflib.namespace import OWL

    from .consistency import Classes, find
    from .ontology import (CONCEPT_LINK, MODULE_LINK, classes, in_namespace, individuals, is_class, property_kind,
                           types_of, value_problem)

    cfg, g = project.config, project.data
    own = individuals(cfg, g)
    if not own:
        return
    lang = cfg.default_language
    own_set, own_classes = set(own), set(classes(cfg, g))
    schemes = {URIRef(cfg.scheme_iri(m.id)): m for m in cfg.modules}
    k = Classes(g)
    never = {p.cls: p.text for p in find(g, sorted(own_classes, key=str), project.label)}
    skip = {RDF.type, RDFS.label, SKOS.prefLabel, SKOS.altLabel, SKOS.definition, RDFS.comment, MODULE_LINK,
            CONCEPT_LINK, OWL.sameAs, OWL.differentFrom, RDFS.seeAlso}

    def members(s) -> set:
        return {c for t in types_of(g, s) for c in k.up(t)}

    for s in own:
        if not any(isinstance(o, Literal) and o.language in (lang, None)
                   for p in (RDFS.label, SKOS.prefLabel) for o in g.objects(s, p)):
            add("error", "individual-name", s, f"is an individual without a name (rdfs:label) in '{lang}'.")
        types = types_of(g, s)
        if not types:
            add("error", "individual-type", s, "is an individual that isn't a member of any class. Add its class.")
        same = set(g.objects(s, OWL.sameAs)) | set(g.subjects(OWL.sameAs, s))
        other = set(g.objects(s, OWL.differentFrom)) | set(g.subjects(OWL.differentFrom, s))
        for o in sorted(same & other, key=str):
            add("error", "individual-same", s, f"is said to be both the same as {project.curie(o)} and different from it.")
        for t in types:
            if in_namespace(cfg, t) and t not in own_classes:
                add("error", "unknown-class", s, f"is a member of a class that does not exist: {project.curie(t)}.")
        mods = [schemes[o] for o in g.objects(s, MODULE_LINK) if o in schemes]
        if len(mods) != 1:
            add("error", "individual-module", s, "is an individual that needs exactly one module: rdfs:isDefinedBy "
                "with the module's IRI.")
        files = project.subject_files.get(s, [])
        if files and len(mods) == 1:
            folder = cfg.module_for_path(files[0])
            if folder is not None and folder != mods[0]:
                add("warning", "wrong-folder", s, f"is stored in the '{folder.title}' folder but belongs to "
                    f"'{mods[0].title}'.")
        mine = members(s)
        clash = next(((a, b) for i, a in enumerate(types) for b in types[i + 1:] if k.never_overlap(a, b)), None)
        if clash:
            add("error", "individual-classes", s, f"is a {project.label(clash[0])} and a {project.label(clash[1])}, "
                "which never overlap.")
        for t in types:
            if t in never or any(c in never for c in k.up(t)):
                add("error", "individual-classes", s, f"is a {project.label(t)}, which can never have members; see "
                    "that class's problem.")
        for p, o in sorted(g.predicate_objects(s), key=lambda x: (str(x[0]), str(x[1]))):
            if p in skip or str(p).startswith((str(SKOS), "http://www.w3.org/ns/adms#", str(OWL))):
                continue
            kind = property_kind(g, p)
            pname = project.label(p)
            if kind == "object" and isinstance(o, Literal):
                add("error", "individual-value", s, f"has the text \"{o}\" as {pname}, which links to things.")
                continue
            if kind == "datatype" and isinstance(o, URIRef):
                add("error", "individual-value", s, f"has a link as {pname}, which holds a value.")
                continue
            if isinstance(o, Literal):
                problem = value_problem(o, g.value(p, RDFS.range)) if kind == "datatype" else ""
                if problem:
                    add("error", "individual-value", s, f"has a {pname} that {problem}.")
            elif isinstance(o, URIRef) and str(o).startswith(cfg.individuals_ns) and o not in own_set:
                add("error", "individual-value", s, f"links as {pname} to an individual that does not exist: "
                    f"{project.curie(o)}.")
            domains = [d for d in g.objects(p, RDFS.domain) if isinstance(d, URIRef)]
            if domains and types and not all(d in mine for d in domains):
                need = ", ".join(project.label(d) for d in domains if d not in mine)
                add("warning", "individual-fit", s, f"uses {pname}, which is meant for a {need}, but isn't one.")
            rng = g.value(p, RDFS.range)
            if kind == "object" and isinstance(rng, URIRef) and is_class(g, rng) and o in own_set and types_of(g, o) \
                    and rng not in members(o):
                add("warning", "individual-fit", s, f"has {project.label(o)} as {pname}, which links to a "
                    f"{project.label(rng)}; {project.label(o)} isn't one.")


# -- reporting ------------------------------------------------------------------
def format_issues(issues: list[Issue], fmt: str = "text") -> str:
    errors = sum(i.severity == ERROR for i in issues)
    warnings = sum(i.severity == WARNING for i in issues)
    if fmt == "json":
        return json.dumps([i.to_dict() for i in issues], indent=2)
    if fmt == "github":
        lines = []
        for i in issues:
            kind = {"error": "error", "warning": "warning"}.get(i.severity, "notice")
            loc = f" file={i.file}" if i.file else ""
            lines.append(f"::{kind}{loc}::{i.message}")
        lines.append(_summary(errors, warnings))
        return "\n".join(lines)
    if fmt == "markdown":
        if not issues:
            return "**Validation passed.** No problems found."
        out = [f"**{_summary(errors, warnings)}**", ""]
        icons = {ERROR: "Error", WARNING: "Warning", INFO: "Note"}
        for i in issues:
            where = f" — `{i.file}`" if i.file else ""
            out.append(f"- **{icons[i.severity]}:** {i.message}{where}")
        return "\n".join(out)
    if not issues:
        return "Validation passed. No problems found."
    out = []
    for i in issues:
        where = f"  [{i.file}]" if i.file else ""
        out.append(f"{i.severity.upper():8} {i.message}{where}")
    out.append("")
    out.append(_summary(errors, warnings))
    return "\n".join(out)


def _summary(errors: int, warnings: int) -> str:
    if not errors and not warnings:
        return "Validation passed."
    return f"{errors} error(s), {warnings} warning(s)."
