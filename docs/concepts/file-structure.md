# File structure

termloom has a **standard structure** for a project's files. Everything termloom writes follows it,
and it is what makes changes small and reviewable. It is a recommendation, not a requirement: files
you write by hand, with several terms in one file, work too.

## The rule: one home file per resource

Every named resource of the vocabulary has exactly one home file.

| Resource | Home file |
| --- | --- |
| A module (its `skos:ConceptScheme`) | `<module>/_scheme.ttl` |
| A term (`skos:Concept`) | `<module>/<id>.ttl`, or `<module>/<first letter>/<id>.ttl` with [`layout: by-letter`](../guides/engineers/large-modules.md) |

`<module>` is the module's folder (`path` in `ontology.yaml`, by default `vocab/<module id>`); a term's
module is its `skos:inScheme`. A term's file holds its statements and the blank nodes they lead to, and
nothing else. Links between terms are stored once: `skos:broader` on the narrower term, and
`skos:topConceptOf` on top terms. See [One term per file](one-term-per-file.md) for why.

### Reserved names

Files whose name starts with `_`, directly in a module folder, are **module-level files**:
`_scheme.ttl` today, and `_ontology.ttl` once termloom supports OWL (below). They never hold a term,
so term identifiers can't start with `_`; `termloom add`, `import-csv` and the editor refuse them.

## Free structure

You may also write files your own way: several terms in one file, a term spread over two files, files
named after a topic. termloom reads every `.ttl` file in the project (except `shapes/` and `dist/`), so
the website, `validate`, `diff`, `merge` and the editor work with them:

| | With files that hold several terms |
| --- | --- |
| Website, `validate`, `diff`, `merge` | Work as usual. |
| Editor (website and `termloom edit`) | Changes a term inside the file and keeps the other terms as they are. |
| Accepting a suggestion | Changes the term inside the file. |
| `termloom add`, `import-csv`, the editor's *new term*, a proposed new term | Find terms in any file, so they never add a term twice. They never overwrite a file that holds other terms. |
| `termloom layout` | Moves only files that hold one term; it leaves the others and says so. |
| `termloom split` | Puts each term back in the file it came from. |

What you lose is what the standard structure gives: a change to one term shows up as a change to a
file with other terms in it, two people editing different terms in the same file can get merge
conflicts, and a file's history mixes the histories of its terms.

## Moving to the standard structure

[`termloom tidy`](../guides/engineers/tidy.md) puts every term and module in its home file, keeping
history where it can. It is optional, never runs by itself, and changes only *where* statements are
stored, not what they say. Teams that want the standard structure enforced can run
`termloom tidy --check` in their pull-request checks.

## Towards a full ontology

The rule is about **resources**, not about SKOS, so it carries over when a vocabulary grows into an
ontology with OWL classes and properties:

| Resource | Home file |
| --- | --- |
| An OWL class, property or individual | `<module>/<id>.ttl`, like a term. Restrictions are blank nodes, so they go with the class they describe. |
| A resource that is both a term and a class | One file, `<module>/<id>.ttl`. |
| Axioms that aren't about one resource (the `owl:Ontology` header and its imports, `owl:AllDisjointClasses`, ...) | `<module>/_ontology.ttl` |

All of a project's resources share one namespace, `base_iri` + id, so their files can't collide; ids
that differ only in upper/lower case will be refused for all of them, as they are for terms now. Until termloom supports OWL,
`termloom tidy` leaves classes, properties and other resources where they are and lists them, so
nothing it places today has to move again later.
