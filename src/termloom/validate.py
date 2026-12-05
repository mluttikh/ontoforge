"""Validation: parse errors, SHACL shapes and SKOS quality rules, in plain language."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import RDF, SKOS

from .namespaces import SH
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
    "wrong-folder": ("warning", "A term is stored in one module's folder but belongs to another module.",
                     "Move the file, or correct `skos:inScheme`."),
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
    by_id: dict[str, list] = defaultdict(list)
    for c in project.concepts():
        s = str(c)
        if s.startswith(base):
            by_id[s[len(base):].casefold()].append(c)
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
def _shacl(project: LoadedProject, add) -> None:
    if len(project.shapes) == 0:
        return
    from pyshacl import validate as shacl_validate

    _, report, _ = shacl_validate(
        project.data, shacl_graph=project.shapes, inference="none", allow_warnings=True, advanced=True
    )
    seen = set()
    for result in report.subjects(RDF.type, SH.ValidationResult):
        focus = report.value(result, SH.focusNode)
        severity = _SEVERITY.get(report.value(result, SH.resultSeverity), ERROR)
        msgs = [str(m) for m in report.objects(result, SH.resultMessage)]
        path = report.value(result, SH.resultPath)
        text = msgs[0] if msgs else f"does not meet the rule for {project.curie(path) if path else 'this term'}"
        key = (str(focus), text)
        if key in seen:
            continue
        seen.add(key)
        add(severity, "shape", focus, text)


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
