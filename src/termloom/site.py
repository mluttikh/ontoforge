"""Static website generator: browse the ontology and give feedback, no server needed."""

from __future__ import annotations

import csv
import difflib
import hashlib
import html
import io
import json
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

from jinja2 import Environment, PackageLoader, select_autoescape
from markupsafe import Markup
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import DCTERMS, OWL, RDF, SKOS

from . import __version__
from .config import STAGES, Config, Module
from .namespaces import MAPPING_PROPERTIES
from .project import LoadedProject, status_of
from .turtle import serialize


@dataclass
class Ref:
    label: str
    url: str
    iri: str
    definition: str = ""
    status: str = ""


@dataclass
class ConceptView:
    iri: str
    curie: str
    slug: str
    label: str
    module: Module | None
    definition: str = ""
    labels: dict[str, str] = field(default_factory=dict)
    definitions: dict[str, str] = field(default_factory=dict)
    synonyms: dict[str, list[str]] = field(default_factory=dict)
    scope_note: str = ""
    example: str = ""
    broader: list[Ref] = field(default_factory=list)
    narrower: list[Ref] = field(default_factory=list)
    related: list[Ref] = field(default_factory=list)
    mappings: list[tuple[str, str, str]] = field(default_factory=list)
    status: str = ""
    deprecated: bool = False
    replaced_by: Ref | None = None
    path: list[Ref] = field(default_factory=list)
    source: str = ""
    file: str = ""
    notes: list[str] = field(default_factory=list)

    @property
    def url(self) -> str:
        return f"c/{self.slug}.html"


@dataclass
class Preview:
    """A site built for a proposed change (pull request) instead of the official version."""

    number: str  # pull-request number, or "" for a local preview
    items: list  # diff.ChangeItem
    official_url: str = ""  # address of the official site
    discussion_url: str = ""  # where to comment on the proposal

    @property
    def by_subject(self) -> dict:
        return {str(i.subject): i for i in self.items}

    @property
    def title(self) -> str:
        return f"proposal #{self.number}" if self.number else "proposed changes"


@dataclass
class TreeNode:
    ref: Ref
    children: list["TreeNode"]


class SiteBuilder:
    def __init__(self, project: LoadedProject, out: Path, preview: Preview | None = None):
        self.p = project
        self.preview = preview
        self.cfg: Config = project.config
        self.out = out
        self.g = project.data
        self.lang = self.cfg.default_language
        self.concepts = project.concepts()
        self.slugs = self._make_slugs()
        self.narrower = self._narrower_index()
        self.version = _git_version(self.cfg.root)
        self.env = Environment(
            loader=PackageLoader("termloom", "templates/site"),
            autoescape=select_autoescape(["html"]),
            trim_blocks=True,
            lstrip_blocks=True,
        )
        self.env.filters["change_html"] = change_html
        self.env.filters["day"] = lambda d, year=True: f"{d.day} {d:%B}" + (f" {d.year}" if year else "")
        from .reviews import load_campaigns

        # Review campaigns aren't shown in previews of pull requests: verdicts belong to the official site.
        self.campaigns = [] if preview else load_campaigns(project)[0]
        self.reviews_of: dict[URIRef, list] = {}
        for c in self.campaigns:
            if c.active():
                for t in c.terms:
                    self.reviews_of.setdefault(t, []).append(c)

    # -- indexes ---------------------------------------------------------------
    def _make_slugs(self) -> dict[URIRef, str]:
        slugs = {}
        base = self.cfg.base_iri
        for c in self.concepts:
            s = str(c)
            local = s[len(base):] if s.startswith(base) else ""
            if not re.fullmatch(r"[A-Za-z0-9_\-.]+", local or ""):
                local = hashlib.sha1(s.encode()).hexdigest()[:12]
            slugs[c] = local
        return slugs

    def _narrower_index(self) -> dict[URIRef, set[URIRef]]:
        idx: dict[URIRef, set[URIRef]] = {}
        for c, b in self.g.subject_objects(SKOS.broader):
            idx.setdefault(b, set()).add(c)
        for b, c in self.g.subject_objects(SKOS.narrower):
            idx.setdefault(b, set()).add(c)
        return idx

    def ref(self, node, root: str) -> Ref:
        if node in self.slugs:
            return Ref(
                label=self.p.label(node),
                url=root + f"c/{self.slugs[node]}.html",
                iri=str(node),
                definition=self._text(node, SKOS.definition),
                status=status_of(self.g, node),
            )
        return Ref(label=self.p.label(node), url=str(node), iri=str(node))

    def _text(self, node, prop, lang: str | None = None) -> str:
        lang = lang or self.lang
        values = [o for o in self.g.objects(node, prop) if isinstance(o, Literal)]
        for v in values:
            if v.language == lang:
                return str(v)
        for v in values:
            if not v.language:
                return str(v)
        return str(values[0]) if values else ""

    def module_of(self, c) -> Module | None:
        schemes = {str(s) for s in self.g.objects(c, SKOS.inScheme)}
        for m in self.cfg.modules:
            if self.cfg.scheme_iri(m.id) in schemes:
                return m
        return None

    def sort_refs(self, refs: list[Ref]) -> list[Ref]:
        return sorted(refs, key=lambda r: r.label.lower())

    def first_path(self, c, root: str) -> list[Ref]:
        path, node, seen = [], c, set()
        while True:
            parents = sorted(self.g.objects(node, SKOS.broader), key=lambda x: self.p.label(x).lower())
            if not parents or parents[0] in seen:
                break
            node = parents[0]
            seen.add(node)
            path.insert(0, self.ref(node, root))
        return path

    def view(self, c: URIRef) -> ConceptView:
        root = "../"
        labels = {}
        for lit in self.g.objects(c, SKOS.prefLabel):
            if isinstance(lit, Literal):
                labels[lit.language or ""] = str(lit)
        definitions = {}
        for lit in self.g.objects(c, SKOS.definition):
            if isinstance(lit, Literal):
                definitions[lit.language or ""] = str(lit)
        synonyms: dict[str, list[str]] = {}
        for lit in self.g.objects(c, SKOS.altLabel):
            if isinstance(lit, Literal):
                synonyms.setdefault(lit.language or "", []).append(str(lit))
        for v in synonyms.values():
            v.sort(key=str.lower)
        mappings = []
        for prop, kind in MAPPING_PROPERTIES.items():
            for o in sorted(self.g.objects(c, prop), key=str):
                mappings.append((kind, str(o), _pretty_url(str(o))))
        replaced = self.g.value(c, DCTERMS.isReplacedBy)
        file = self.p.file_of(c)
        source = ""
        if file is not None and file in self.p.files:
            source = serialize(self.p.files[file], self.p.prefixes, self.cfg.languages)
        notes = [str(n) for n in self.g.objects(c, SKOS.note)] + [str(n) for n in self.g.objects(c, SKOS.changeNote)]
        return ConceptView(
            iri=str(c),
            curie=self.p.curie(c),
            slug=self.slugs[c],
            label=self.p.label(c),
            module=self.module_of(c),
            definition=self._text(c, SKOS.definition),
            labels=labels,
            definitions=definitions,
            synonyms=synonyms,
            scope_note=self._text(c, SKOS.scopeNote),
            example=self._text(c, SKOS.example),
            broader=self.sort_refs([self.ref(b, root) for b in self.g.objects(c, SKOS.broader)]),
            narrower=self.sort_refs([self.ref(n, root) for n in self.narrower.get(c, set())]),
            related=self.sort_refs([self.ref(r, root) for r in set(self.g.objects(c, SKOS.related)) | set(self.g.subjects(SKOS.related, c))]),
            mappings=mappings,
            status=status_of(self.g, c),
            deprecated=(c, OWL.deprecated, Literal(True)) in self.g,
            replaced_by=self.ref(replaced, root) if replaced is not None else None,
            path=self.first_path(c, root),
            source=source,
            file=str(file.relative_to(self.cfg.root)) if file else "",
            notes=notes,
        )

    def tree(self, module: Module, root: str) -> list[TreeNode]:
        scheme = URIRef(self.cfg.scheme_iri(module.id))
        members = {c for c in self.concepts if (c, SKOS.inScheme, scheme) in self.g}

        def is_top(c):
            parents = set(self.g.objects(c, SKOS.broader))
            return not (parents & members)

        def build(c, seen):
            kids = [k for k in self.narrower.get(c, set()) if k not in seen]
            nodes = [build(k, seen | {k}) for k in kids]
            return TreeNode(self.ref(c, root), sorted(nodes, key=lambda n: n.ref.label.lower()))

        tops = [build(c, {c}) for c in members if is_top(c)]
        return sorted(tops, key=lambda n: n.ref.label.lower())

    # -- feedback ----------------------------------------------------------------
    def feedback_links(self, v: ConceptView) -> dict[str, str]:
        gh = self.cfg.github
        if not gh.enabled:
            return {}
        base = f"{gh.url}/issues/new?"
        page = (self.cfg.site_url.rstrip("/") + "/" + v.url) if self.cfg.site_url else v.url
        term = f"{v.label} ({v.iri})"
        common = {"concept": term, "page": page, "version": self.version or "unknown"}

        def url(template: str, title: str, **fields) -> str:
            return base + urlencode({"template": template, "title": title, **common, **fields})

        return {
            "comment": url("term-comment.yml", f"[comment] {v.label}", current=v.definition),
            "change": url("suggest-change.yml", f"[change] {v.label}", current=v.definition),
            "new": url("new-term.yml", f"[new term] under {v.label}", parent=term),
        }

    def review_links(self, v: ConceptView, campaign) -> dict[str, str]:
        """GitHub issue-form links for each verdict on a term in a campaign."""
        gh = self.cfg.github
        if not gh.enabled:
            return {}
        page = (self.cfg.site_url.rstrip("/") + "/" + v.url) if self.cfg.site_url else v.url
        common = {"template": "review.yml", "title": f"[review] {v.label}", "review": campaign.id,
                  "concept": f"{v.label} ({v.iri})", "page": page, "version": self.version or "unknown"}
        return {verdict: f"{gh.url}/issues/new?" + urlencode({**common, "verdict": verdict})
                for verdict in ("Looks good", "Needs a change", "Not sure")}

    def review_items(self, views: dict, campaign) -> list[dict]:
        return [{"c": views[t], "links": self.review_links(views[t], campaign)} for t in campaign.terms if t in views]

    def repo_links(self, v: ConceptView) -> dict[str, str]:
        gh = self.cfg.github
        if not gh.enabled or not v.file:
            return {}
        rel = f"{gh.path}/{v.file}" if gh.path else v.file
        return {
            "view": f"{gh.url}/blob/{gh.branch}/{rel}",
            "edit": f"{gh.url}/edit/{gh.branch}/{rel}",
            "history": f"{gh.url}/commits/{gh.branch}/{rel}",
        }

    # -- output ------------------------------------------------------------------
    def published_graph(self) -> Graph:
        """The data plus derived inverse links, for consumers."""
        g = Graph()
        for t in self.g:
            g.add(t)
        for c, b in self.g.subject_objects(SKOS.broader):
            g.add((b, SKOS.narrower, c))
        for c, s in self.g.subject_objects(SKOS.topConceptOf):
            g.add((s, SKOS.hasTopConcept, c))
        return g

    def render(self, template: str, target: str, **ctx) -> None:
        depth = target.count("/")
        root = "../" * depth
        html_text = self.env.get_template(template).render(
            cfg=self.cfg, root=root, stages=STAGES, version=self.version, tool_version=__version__,
            preview=self.preview, active_campaigns=[c for c in self.campaigns if c.active()],
            built=datetime.now(timezone.utc).strftime("%Y-%m-%d"), **ctx,
        )
        path = self.out / target
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html_text, encoding="utf-8")

    def build(self) -> int:
        if self.out.exists():
            shutil.rmtree(self.out)
        (self.out / "assets").mkdir(parents=True)
        static = Path(__file__).parent / "templates" / "site" / "static"
        for f in static.iterdir():
            shutil.copy(f, self.out / "assets" / f.name)

        views = {c: self.view(c) for c in self.concepts}
        modules = []
        for m in self.cfg.modules:
            members = [v for v in views.values() if v.module and v.module.id == m.id]
            counts = {}
            for v in members:
                counts[v.status or "unknown"] = counts.get(v.status or "unknown", 0) + 1
            modules.append({"module": m, "count": len(members), "statuses": counts})

        self.render("index.html", "index.html", modules=modules, total=len(views),
                    downloads=self.write_downloads())
        for item in modules:
            m = item["module"]
            self.render("module.html", f"m/{m.id}.html", module=m, tree=self.tree(m, "../"), count=item["count"],
                        statuses=item["statuses"], scheme_definition=self._text(URIRef(self.cfg.scheme_iri(m.id)), SKOS.definition))
        for c, v in views.items():
            change = self.preview.by_subject.get(v.iri) if self.preview else None
            reviews = [{"campaign": rc, "links": self.review_links(v, rc)} for rc in self.reviews_of.get(c, [])]
            self.render("concept.html", v.url, c=v, feedback=self.feedback_links(v), repo=self.repo_links(v), change=change,
                        graph=Markup(neighbourhood_svg(v)), language_names=LANGUAGE_NAMES, reviews=reviews)
        self.render("feedback.html", "feedback.html")
        if self.campaigns:
            self.render("reviews.html", "reviews.html", campaigns=self.campaigns)
            for rc in self.campaigns:
                self.render("review.html", rc.page, campaign=rc, items=self.review_items(views, rc))
        if self.preview:
            self.render("changes.html", "changes.html", items=self.preview.items,
                        urls={c: v.url for c, v in views.items()})
        self.write_search_index(views)
        if self.cfg.github.enabled and not self.preview:
            from .editing import write_editor

            write_editor(self.cfg, self.out / "edit")
        return len(views)

    def write_downloads(self) -> list[dict]:
        d = self.out / "downloads"
        d.mkdir(parents=True, exist_ok=True)
        g = self.published_graph()
        name = self.cfg.prefix
        files = []
        ttl = serialize(g, self.p.prefixes, self.cfg.languages)
        (d / f"{name}.ttl").write_text(ttl, encoding="utf-8")
        files.append({"name": f"{name}.ttl", "label": "Turtle (RDF)"})
        g.serialize(destination=str(d / f"{name}.jsonld"), format="json-ld", auto_compact=True)
        files.append({"name": f"{name}.jsonld", "label": "JSON-LD"})
        if len(self.p.shapes):
            (d / f"{name}-shapes.ttl").write_text(serialize(self.p.shapes, self.p.prefixes, self.cfg.languages), encoding="utf-8")
            files.append({"name": f"{name}-shapes.ttl", "label": "SHACL rules"})
        buf = io.StringIO()
        writer = csv.writer(buf)
        langs = self.cfg.languages
        writer.writerow(["id", "module", "label", "definition", "broader", "synonyms", "related", "status",
                         *[f"label@{l}" for l in langs[1:]], *[f"definition@{l}" for l in langs[1:]]])
        for c in self.concepts:
            m = self.module_of(c)
            writer.writerow([
                self.slugs[c], m.id if m else "", self.p.label(c), self._text(c, SKOS.definition),
                "; ".join(sorted(self.slugs.get(b, str(b)) for b in self.g.objects(c, SKOS.broader))),
                "; ".join(sorted(str(a) for a in self.g.objects(c, SKOS.altLabel) if getattr(a, "language", None) in (None, self.lang))),
                "; ".join(sorted(self.slugs.get(r, str(r)) for r in self.g.objects(c, SKOS.related))),
                status_of(self.g, c),
                *[self._label_exact(c, l) for l in langs[1:]],
                *[self._text_exact(c, SKOS.definition, l) for l in langs[1:]],
            ])
        (d / f"{name}.csv").write_text(buf.getvalue(), encoding="utf-8")
        files.append({"name": f"{name}.csv", "label": "Spreadsheet (CSV)"})
        return files

    def _label_exact(self, c, lang):
        return self._text_exact(c, SKOS.prefLabel, lang)

    def _text_exact(self, c, prop, lang):
        for o in self.g.objects(c, prop):
            if isinstance(o, Literal) and o.language == lang:
                return str(o)
        return ""

    def write_search_index(self, views: dict) -> None:
        entries = []
        for v in views.values():
            entries.append({
                "l": v.label,
                "o": [x for lang, lbl in v.labels.items() if lang != self.lang for x in [lbl]],
                "s": [s for syns in v.synonyms.values() for s in syns],
                "d": v.definition[:160],
                "u": v.url,
                "m": v.module.title if v.module else "",
                "x": v.status,
            })
        entries.sort(key=lambda e: e["l"].lower())
        js = "window.TERMLOOM_INDEX = " + json.dumps(entries, ensure_ascii=False) + ";\n"
        (self.out / "assets" / "search-index.js").write_text(js, encoding="utf-8")


LANGUAGE_NAMES = {
    "en": "English", "nl": "Dutch", "de": "German", "fr": "French", "es": "Spanish", "it": "Italian",
    "pt": "Portuguese", "da": "Danish", "sv": "Swedish", "no": "Norwegian", "fi": "Finnish", "pl": "Polish",
}


def _pretty_url(url: str) -> str:
    return re.sub(r"^https?://(www\.)?", "", url).rstrip("/")


def _git_version(root: Path) -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=root, capture_output=True,
                              text=True, check=True).stdout.strip()
    except Exception:
        return ""


# -- neighbourhood diagram ------------------------------------------------------
def _clip(text: str, n: int = 26) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"


def neighbourhood_svg(v: ConceptView, max_items: int = 8) -> str:
    """A small static diagram: broader terms | this term | narrower terms, related below."""
    W, BW, BH, GAP = 760, 200, 36, 12
    cols = {"broader": 24, "self": 280, "narrower": 536}
    broader, narrower, related = v.broader[:max_items], v.narrower[:max_items], v.related[:max_items]
    rows = max(len(broader), len(narrower), 1)
    top = 40
    side_h = rows * (BH + GAP) - GAP
    cy = top + side_h / 2
    rel_top = top + side_h + 40
    H = int(rel_top + (len(related) * (BH + GAP)) + (16 if related else -16))
    e = html.escape
    parts = [
        f'<svg class="graph" viewBox="0 0 {W} {H}" role="img" aria-label="How {e(v.label)} relates to other terms">',
        '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" class="arrowhead"/></marker></defs>',
    ]
    if broader:
        parts.append(f'<text x="{cols["broader"]}" y="22" class="col">Broader</text>')
    if narrower:
        parts.append(f'<text x="{cols["narrower"]}" y="22" class="col">Narrower</text>')

    def node(x, y, ref: Ref | None, label: str, cls: str) -> str:
        inner = (f'<rect x="{x}" y="{y}" width="{BW}" height="{BH}" rx="8" class="{cls}"/>'
                 f'<text x="{x + BW / 2}" y="{y + BH / 2 + 4.5}" text-anchor="middle" class="{"me-t" if cls == "me" else "n-t"}">{e(_clip(label))}</text>')
        if ref is None:
            return inner
        return f'<a href="{e(ref.url)}"><title>{e(ref.label)}: {e(ref.definition)}</title>{inner}</a>'

    def ys(n):
        start = cy - (n * (BH + GAP) - GAP) / 2
        return [start + i * (BH + GAP) for i in range(n)]

    for y, r in zip(ys(len(broader)), broader):
        parts.append(f'<path d="M{cols["broader"] + BW} {y + BH / 2} C {cols["self"] - 30} {y + BH / 2}, {cols["broader"] + BW + 30} {cy}, {cols["self"]} {cy}" class="edge" marker-end="url(#arr)"/>')
        parts.append(node(cols["broader"], y, r, r.label, "n"))
    for y, r in zip(ys(len(narrower)), narrower):
        parts.append(f'<path d="M{cols["self"] + BW} {cy} C {cols["narrower"] - 30} {cy}, {cols["self"] + BW + 30} {y + BH / 2}, {cols["narrower"]} {y + BH / 2}" class="edge" marker-end="url(#arr)"/>')
        parts.append(node(cols["narrower"], y, r, r.label, "n"))
    if len(v.narrower) > max_items:
        parts.append(f'<text x="{cols["narrower"]}" y="{top + side_h + 18}" class="col">+{len(v.narrower) - max_items} more</text>')
    if related:
        parts.append(f'<text x="{cols["self"] + BW / 2 + 8}" y="{rel_top - 14}" class="col">Related</text>')
    for i, r in enumerate(related):
        y = rel_top + i * (BH + GAP)
        parts.append(f'<path d="M{cols["self"] + BW / 2} {cy + BH / 2} V {y}" class="edge rel"/>' if i == 0 else "")
        parts.append(node(cols["self"], y, r, r.label, "n rel"))
    parts.append(node(cols["self"], cy - BH / 2, None, v.label, "me"))
    if not (broader or narrower or related):
        parts.append(f'<text x="{W / 2}" y="{cy + BH}" text-anchor="middle" class="col">No links to other terms yet</text>')
    parts.append("</svg>")
    return "".join(parts)


def _word_diff(old: str, new: str) -> Markup:
    """Show only the words that changed: removed words struck through, added words highlighted."""
    a, b = re.findall(r"\S+|\s+", old), re.findall(r"\S+|\s+", new)
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            out.append(html.escape("".join(a[i1:i2])))
            continue
        if i2 > i1:
            out.append(f"<del>{html.escape(''.join(a[i1:i2]))}</del>")
        if j2 > j1:
            out.append(f"<ins>{html.escape(''.join(b[j1:j2]))}</ins>")
    return Markup("".join(out))


def change_html(f) -> Markup:
    """One field change (diff.FieldChange) as HTML."""
    esc = lambda items: html.escape(", ".join(items))  # noqa: E731
    if len(f.old) == 1 and len(f.new) == 1:
        old, new = f.old[0], f.new[0]
        if difflib.SequenceMatcher(None, old, new).ratio() > 0.5:
            return _word_diff(old, new)
        return Markup(f"<del>{html.escape(old)}</del> → <ins>{html.escape(new)}</ins>")
    if f.old and f.new:
        return Markup(f"<del>{esc(f.old)}</del> → <ins>{esc(f.new)}</ins>")
    if f.new:
        return Markup(f"<ins>{esc(f.new)}</ins> (added)")
    return Markup(f"<del>{esc(f.old)}</del> (removed)")
