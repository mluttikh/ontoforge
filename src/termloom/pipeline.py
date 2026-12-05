"""The ontology pipeline: each module has a stage (vocabulary, metadata, taxonomy, thesaurus, ontology,
knowledge graph; see STAGES in config.py). This module holds what depends on it:

- checks that only make sense from a stage on (validate calls ``stage_checks``);
- readiness: what a module still needs for its next stage (``readiness``);
- competency questions: the questions a module's ontology must answer, in ``questions/<module>.yaml``,
  each optionally with a SPARQL query that is run against the data and example files.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field, replace
from pathlib import Path

import yaml
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import OWL, RDF, RDFS, SKOS

from .config import STAGES, Config, Module
from .namespaces import ADMS
from .project import LoadedProject

STAGE_KEYS = list(STAGES)
MANY_TOP_TERMS = 12  # more top terms than this, and the tree is hard to use
COMPOUND = re.compile(r"\s(and|or|&)\s|/", re.I)
QUESTIONS_DIR = "questions"


def at_least(module: Module | None, stage: str) -> bool:
    return module is not None and module.stage_index >= STAGE_KEYS.index(stage)


def next_stage(module: Module) -> str | None:
    i = module.stage_index
    return STAGE_KEYS[i + 1] if i + 1 < len(STAGE_KEYS) else None


# -- what the checks look at --------------------------------------------------------------------------

class Facts:
    """Per module, the facts the stage checks and readiness need, computed once."""

    def __init__(self, project: LoadedProject):
        from .ontology import classes, module_of, properties

        self.p = project
        cfg, g = project.config, project.data
        self.cfg, self.g = cfg, g
        self.lang = cfg.default_language
        schemes = {URIRef(cfg.scheme_iri(m.id)): m for m in cfg.modules}
        self.terms: dict[str, list[URIRef]] = defaultdict(list)
        self.module_of: dict[URIRef, Module] = {}
        for c in project.concepts():
            for s in g.objects(c, SKOS.inScheme):
                if s in schemes:
                    self.terms[schemes[s].id].append(c)
                    self.module_of.setdefault(c, schemes[s])
        self.classes: dict[str, list[URIRef]] = defaultdict(list)
        self.properties: dict[str, list[URIRef]] = defaultdict(list)
        for kind, items in (("classes", classes(cfg, g)), ("properties", properties(cfg, g))):
            for s in items:
                m = module_of(cfg, g, s)
                if m is not None:
                    getattr(self, kind)[m.id].append(s)
                    self.module_of[s] = m
        self.narrower: dict[URIRef, set] = defaultdict(set)
        for c, b in g.subject_objects(SKOS.broader):
            self.narrower[b].add(c)

    def texts(self, node, pred) -> dict[str, list[str]]:
        out: dict[str, list[str]] = defaultdict(list)
        for o in self.g.objects(node, pred):
            if isinstance(o, Literal):
                out[o.language or ""].append(str(o))
        return out

    def text(self, node, pred, lang: str | None = None) -> str:
        t = self.texts(node, pred)
        found = t.get(lang or self.lang) or t.get("") or []
        return found[0] if found else ""

    def tops(self, module: Module) -> list[URIRef]:
        members = set(self.terms[module.id])
        return [c for c in self.terms[module.id] if not (set(self.g.objects(c, SKOS.broader)) & members)]

    # The findings of each check, as lists of nodes.
    def circular(self, module: Module) -> list[URIRef]:
        """Definitions that use the term's own name where they should say what kind of thing it is: in the first
        few words ("A pallet that ..."), not in passing later on ("... lifted by a pallet jack")."""
        found = []
        for c in self.terms[module.id]:
            name, definition = self.text(c, SKOS.prefLabel), self.text(c, SKOS.definition)
            start = " ".join(re.findall(r"[\w'-]+", definition)[:len(name.split()) + 3])
            if len(name) >= 3 and re.search(rf"(?<!\w){re.escape(name)}s?(?!\w)", start, re.I):
                found.append(c)
        return found

    def compound(self, module: Module) -> list[URIRef]:
        return [c for c in self.terms[module.id] if COMPOUND.search(self.text(c, SKOS.prefLabel))]

    def synonym_clashes(self, module: Module) -> list[tuple[URIRef, str, URIRef]]:
        names = {}
        for c in self.terms[module.id]:
            for lang, labels in self.texts(c, SKOS.prefLabel).items():
                for label in labels:
                    names[(lang, label.strip().lower())] = c
        out = []
        for c in self.terms[module.id]:
            for lang, alts in self.texts(c, SKOS.altLabel).items():
                for alt in alts:
                    other = names.get((lang, alt.strip().lower()))
                    if other is not None and other != c:
                        out.append((c, alt, other))
        return out

    def single_narrower(self, module: Module) -> list[URIRef]:
        members = set(self.terms[module.id])
        return [c for c in self.terms[module.id] if len(self.narrower.get(c, set()) & members) == 1]

    def untranslated(self, module: Module) -> list[tuple[URIRef, list[str]]]:
        out = []
        for c in self.terms[module.id]:
            names, definitions = self.texts(c, SKOS.prefLabel), self.texts(c, SKOS.definition)
            missing = [lang for lang in self.cfg.languages
                       if not names.get(lang) or (definitions and not definitions.get(lang))]
            if missing:
                out.append((c, missing))
        return out

    def without(self, module: Module, pred) -> list[URIRef]:
        return [c for c in self.terms[module.id] if not self.text(c, pred)]

    def without_status(self, module: Module) -> list[URIRef]:
        return [c for c in self.terms[module.id] if self.g.value(c, ADMS.status) is None]

    def orphans(self, module: Module) -> list[URIRef]:
        return [c for c in self.terms[module.id]
                if self.g.value(c, SKOS.broader) is None and self.g.value(c, SKOS.topConceptOf) is None]

    def properties_without_domain_or_range(self, module: Module) -> list[tuple[URIRef, list[str]]]:
        out = []
        for s in self.properties[module.id]:
            if (s, RDF.type, OWL.AnnotationProperty) in self.g:
                continue
            missing = [w for w, p in (("used for (domain)", RDFS.domain), ("value (range)", RDFS.range))
                       if self.g.value(s, p) is None]
            if missing:
                out.append((s, missing))
        return out

    def classes_without_definition(self, module: Module) -> list[URIRef]:
        return [s for s in self.classes[module.id] if not (self.text(s, SKOS.definition) or self.text(s, RDFS.comment))]


# -- checks for validate ------------------------------------------------------------------------------

def stage_checks(project: LoadedProject, add, facts: Facts | None = None) -> None:
    """The validation rules that depend on a module's stage (see RULES in validate.py)."""
    f = facts or Facts(project)
    for m in project.config.modules:
        for c in f.circular(m):
            add("warning", "circular-definition", c, f"has a definition that uses its own name, "
                f"'{f.text(c, SKOS.prefLabel)}'. Say what kind of thing it is and what sets it apart, in other words.")
        for c in f.compound(m):
            add("info", "compound-name", c, f"has a name with 'and', 'or' or '/': '{f.text(c, SKOS.prefLabel)}'. "
                "If it covers two things, make two terms.")
        for c, alt, other in f.synonym_clashes(m):
            add("warning", "synonym-is-other-term", c, f"has the synonym '{alt}', which is the name of another "
                f"term, {project.describe(other)}. Remove the synonym, or merge the terms.")
        if at_least(m, "taxonomy"):
            for c in f.single_narrower(m):
                add("info", "single-narrower", c, "has only one narrower term. Is the narrower term really "
                    "different, or are more kinds missing?")
            tops = f.tops(m)
            if len(tops) > MANY_TOP_TERMS:
                add("info", "many-top-terms", URIRef(project.config.scheme_iri(m.id)),
                    f"has {len(tops)} top terms. Group them under a few broader terms, so the tree is easier to use.")
        if at_least(m, "thesaurus") and len(project.config.languages) > 1:
            for c, langs in f.untranslated(m):
                add("warning", "missing-translation", c, f"has no name or definition in {', '.join(langs)}.")
        if at_least(m, "ontology"):
            for s, missing in f.properties_without_domain_or_range(m):
                add("warning", "property-domain-range", s, f"doesn't say its {' or '.join(missing)}.")
    for q in load_questions(project.config)[1]:
        add("error", "competency-question", None, q)
    for m, results in run_questions(project).items():
        for r in results:
            if r.status == "fail":
                add("warning", "competency-question", None,
                    f"{r.file}: the ontology doesn't answer '{r.question}' as expected: {r.detail}")
            elif r.status == "error":
                add("error", "competency-question", None, f"{r.file}: the query of '{r.question}' fails: {r.detail}")


# -- readiness ----------------------------------------------------------------------------------------

@dataclass
class Check:
    stage: str  # the stage that needs it
    text: str  # what it checks, as a goal
    ok: bool
    detail: str = ""  # e.g. "37 of 39 terms"
    items: list[str] = field(default_factory=list)  # the first few that miss it, as "Label (prefix:id)"
    advice: bool = False  # worth doing, but doesn't hold the module back

    def to_dict(self) -> dict:
        return {"stage": self.stage, "text": self.text, "ok": self.ok, "detail": self.detail, "items": self.items,
                "advice": self.advice}


@dataclass
class Readiness:
    module: Module
    next: str | None
    checks: list[Check]  # for the current and the next stage

    @property
    def ready(self) -> bool:
        return all(c.ok or c.advice for c in self.checks)

    def groups(self) -> list[tuple[str, str, list[Check]]]:
        """(stage, "earlier" | "now" | "next", checks) in order; of earlier stages only what is still open."""
        out = []
        for stage in STAGE_KEYS:
            checks = [c for c in self.checks if c.stage == stage]
            when = "now" if stage == self.module.stage else "next" if stage == self.next else "earlier"
            if when == "earlier":
                checks = [c for c in checks if not c.ok]
            if checks:
                out.append((stage, when, checks))
        return out

    def to_dict(self) -> dict:
        return {"stage": self.module.stage, "next": self.next, "nextLabel": STAGES.get(self.next or "", ""),
                "ready": self.ready, "checks": [c.to_dict() for c in self.checks]}


def readiness(project: LoadedProject, facts: Facts | None = None, questions: dict | None = None) -> dict[str, Readiness]:
    """For each module: the checks of its own stage and of the next one (what it still needs to move up)."""
    f = facts or Facts(project)
    q = questions if questions is not None else run_questions(project)
    out = {}
    for m in project.config.modules:
        nxt = next_stage(m)
        wanted = {STAGE_KEYS[i] for i in range(1, min(m.stage_index + 2, len(STAGE_KEYS)))}
        checks = [c for c in _checks(project, f, m, q.get(m.id, [])) if c.stage in wanted]
        out[m.id] = Readiness(m, nxt, checks)
    return out


def _checks(project: LoadedProject, f: Facts, m: Module, questions: list) -> list[Check]:
    terms = f.terms[m.id]
    n = len(terms)

    def every(stage, text, missing, of=terms, what="terms"):
        missing = list(missing)
        nodes = [x[0] if isinstance(x, tuple) else x for x in missing]
        total = len(of)
        return Check(stage, text, not missing and total > 0,
                     f"{total - len(missing)} of {total} {what}" if total else f"no {what} yet",
                     [project.describe(x) for x in nodes[:5]])

    def none(stage, text, found):
        found = list(found)
        nodes = [x[0] if isinstance(x, tuple) else x for x in found]
        return Check(stage, text, not found, f"{len(found)} found" if found else "",
                     [project.describe(x) for x in nodes[:5]])

    checks = [
        # metadata: terms are usable on their own, and someone looks after them
        every("metadata", "Every term has a definition", f.without(m, SKOS.definition)),
        none("metadata", "No definition repeats the term's own name", f.circular(m)),
        every("metadata", "Every term has a status", f.without_status(m)),
        Check("metadata", "The module has a steward", bool(m.steward), m.steward or "not set in ontology.yaml"),
        # taxonomy: every term has its place in one tree
        every("taxonomy", "Every term has a broader term, or is a top term", f.orphans(m)),
        Check("taxonomy", f"At most {MANY_TOP_TERMS} top terms", 0 < len(f.tops(m)) <= MANY_TOP_TERMS,
              f"{len(f.tops(m))} top terms", advice=True),
        replace(none("taxonomy", "No term with only one narrower term", f.single_narrower(m)), advice=True),
        # thesaurus: synonyms, related terms and every language
        Check("thesaurus", "Synonyms are recorded", any(f.texts(c, SKOS.altLabel) for c in terms),
              f"{sum(1 for c in terms if f.texts(c, SKOS.altLabel))} of {n} terms have synonyms"),
        Check("thesaurus", "Related terms are linked", any(f.g.value(c, SKOS.related) is not None for c in terms),
              f"{sum(1 for c in terms if f.g.value(c, SKOS.related) is not None)} of {n} terms have related terms"),
        none("thesaurus", "No synonym is the name of another term", f.synonym_clashes(m)),
    ]
    if len(project.config.languages) > 1:
        checks.append(every("thesaurus", f"Names and definitions in every language ({', '.join(project.config.languages)})",
                            f.untranslated(m)))
    classes = f.classes[m.id]
    answered = [r for r in questions if r.status == "pass"]
    checks += [
        # ontology: classes and properties, driven by the questions the data must answer
        Check("ontology", "Competency questions are written down", bool(questions),
              f"{len(questions)} in {QUESTIONS_DIR}/{m.id}.yaml" if questions else f"add {QUESTIONS_DIR}/{m.id}.yaml"),
        Check("ontology", "The ontology has classes", bool(classes), f"{len(classes)} classes"),
        every("ontology", "Every class has a definition", f.classes_without_definition(m), classes, "classes"),
        none("ontology", "Every property says what it is used for and what its value is",
             f.properties_without_domain_or_range(m)),
        none("ontology", "No class that can never have members", _unsatisfiable(project, classes)),
        # knowledge graph: the questions are answered by real data
        Check("knowledge-graph", "Every competency question has a query that answers it",
              bool(questions) and len(answered) == len(questions),
              f"{len(answered)} of {len(questions)} answered" if questions else "no questions yet"),
        Check("knowledge-graph", "Example data shows the ontology in use", any(r.data for r in questions),
              "example data files in the questions" if any(r.data for r in questions) else "none yet", advice=True),
    ]
    return checks


def _unsatisfiable(project: LoadedProject, classes: list) -> list:
    from .consistency import find

    return [p.cls for p in find(project.data, sorted(classes, key=str), project.label)]


# -- competency questions -----------------------------------------------------------------------------

@dataclass
class Question:
    module: str
    file: str
    question: str
    query: str = ""
    expect: object = "some"  # "some", "none", or a list of identifiers that must be among the answers
    data: list[str] = field(default_factory=list)  # example data files, relative to the project


@dataclass
class Result:
    question: str
    file: str
    status: str  # "pass", "fail", "error" (the query can't run), "open" (no query yet)
    detail: str = ""
    data: list[str] = field(default_factory=list)
    query: str = ""

    def to_dict(self) -> dict:
        return {"question": self.question, "status": self.status, "detail": self.detail}


def load_questions(cfg: Config) -> tuple[list[Question], list[str]]:
    """The competency questions of every module, and the problems with the files."""
    folder = cfg.root / QUESTIONS_DIR
    questions: list[Question] = []
    problems: list[str] = []
    if not folder.is_dir():
        return questions, problems
    modules = {m.id for m in cfg.modules}
    for path in sorted(folder.glob("*.y*ml")):
        rel = f"{QUESTIONS_DIR}/{path.name}"
        if path.stem not in modules:
            problems.append(f"{rel}: there is no module '{path.stem}'; name the file after a module's id.")
            continue
        try:
            items = yaml.safe_load(path.read_text(encoding="utf-8")) or []
        except yaml.YAMLError as e:
            problems.append(f"{rel} can't be read: {e}")
            continue
        if isinstance(items, dict):
            items = items.get("questions") or []
        if not isinstance(items, list):
            problems.append(f"{rel} should be a list of questions.")
            continue
        for i, item in enumerate(items, 1):
            if isinstance(item, str):
                item = {"question": item}
            if not isinstance(item, dict) or not str(item.get("question", "")).strip():
                problems.append(f"{rel}, question {i}: needs 'question'.")
                continue
            expect = item.get("expect", "some")
            if not (expect in ("some", "none") or isinstance(expect, list)):
                problems.append(f"{rel}, question {i}: 'expect' is some, none, or a list of identifiers.")
                continue
            data = item.get("data") or []
            data = [data] if isinstance(data, str) else [str(d) for d in data]
            missing = [d for d in data if not (cfg.root / d).is_file()]
            if missing:
                problems.append(f"{rel}, question {i}: the example data {', '.join(missing)} doesn't exist.")
                continue
            questions.append(Question(path.stem, rel, str(item["question"]).strip(), str(item.get("query") or "").strip(),
                                      expect, data))
    return questions, problems


def example_files(cfg: Config) -> set[Path]:
    """The example data files the competency questions use (resolved paths). They are Turtle files in the
    project, but not part of the vocabulary: the project leaves them out, and fmt formats them."""
    if not (cfg.root / QUESTIONS_DIR).is_dir():
        return set()
    return {(cfg.root / d).resolve() for q in load_questions(cfg)[0] for d in q.data}


def run_questions(project: LoadedProject) -> dict[str, list[Result]]:
    """Run every question's query against the project's data plus its example data. Per module."""
    from .turtle import parse_turtle

    cfg = project.config
    out: dict[str, list[Result]] = defaultdict(list)
    prefixes = "".join(f"PREFIX {p}: <{ns}>\n" for p, ns in {**project.prefixes, **cfg.all_prefixes()}.items())
    examples: dict[str, Graph] = {}
    for q in load_questions(cfg)[0]:
        r = Result(q.question, q.file, "open", "no query yet", q.data, q.query)
        out[q.module].append(r)
        if not q.query:
            continue
        g = project.data
        if q.data:  # the project's data plus the examples, in a copy
            g = Graph()
            for t in project.data:
                g.add(t)
        try:
            for d in q.data:
                if d not in examples:
                    examples[d] = parse_turtle((cfg.root / d).read_text(encoding="utf-8"), d) if d.endswith(".ttl") \
                        else Graph().parse(cfg.root / d)
                for t in examples[d]:
                    g.add(t)
            res = g.query(prefixes + q.query)
        except Exception as e:  # syntax errors in the query or the data
            r.status, r.detail = "error", str(e).splitlines()[0][:300]
            continue
        if res.type == "ASK":
            answers, found = [], bool(res.askAnswer)
        else:
            answers = [str(v) for row in res for v in row if v is not None]
            found = bool(answers)
        if q.expect == "some":
            ok, detail = found, f"{len(answers)} answers" if answers else ("yes" if found else "no answers")
        elif q.expect == "none":
            ok, detail = not found, "no answers" if not found else f"{len(answers) or 'some'} answers, expected none"
        else:
            wanted = [str(x) for x in q.expect]
            got = {a.rsplit("/", 1)[-1].rsplit("#", 1)[-1] for a in answers} | set(answers)
            miss = [w for w in wanted if w not in got and project.curie(URIRef(w)) not in got]
            ok, detail = not miss, "all expected answers" if not miss else f"missing {', '.join(miss)}"
        r.status, r.detail = ("pass" if ok else "fail"), detail
    return dict(out)


def questions_path(cfg: Config, module_id: str) -> Path:
    return cfg.root / QUESTIONS_DIR / f"{module_id}.yaml"
