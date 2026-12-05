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

Names starting with `_`, directly in a module folder, are **module-level**: `_scheme.ttl` today, and
`_ontology.ttl` and the folder `_ontology/` once termloom supports OWL (below). They never hold terms,
so term identifiers can't start with `_`. The one exception is the folder named just `_`, which
`layout: by-letter` uses for identifiers that don't start with a letter or digit.

Term identifiers also can't contain `/`: letters, digits, dashes, dots and underscores only.
`termloom add`, `import-csv` and the editor refuse other identifiers.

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

termloom doesn't support OWL classes and properties yet, but the structure is ready for them, so that
nothing in the vocabulary has to move or be renamed when a module grows into an ontology.

```text
vocab/<module>/_scheme.ttl            the module (a concept scheme)
vocab/<module>/<id>.ttl               terms (concepts), as today
vocab/<module>/_ontology.ttl          the ontology header, imports, and axioms about no single class
vocab/<module>/_ontology/<Id>.ttl     one class or property per file
```

| Resource | IRI | Home file |
| --- | --- | --- |
| A term (concept) | `<base_iri><id>`, e.g. `…/def/pallet` | `<module>/<id>.ttl` |
| An OWL class or property | `<base_iri>ontology/<Id>`, e.g. `…/def/ontology/Pallet` | `<module>/_ontology/<Id>.ttl`, with its restrictions (blank nodes) |
| The ontology header (`owl:Ontology`, imports), `owl:AllDisjointClasses` and other axioms about no single resource | | `<module>/_ontology.ttl` |

The rule stays the same, one home file per resource. Classes and properties get their own namespace
and folder, apart from the terms:

- **A concept and a class are different things.** The concept *Pallet* is a word and its agreed
  meaning, for people; the class `Pallet` is the set of pallets in your data, for systems. You
  usually want both, linked, rather than one IRI that is both (SKOS advises against treating concepts
  as classes, and tools handle such "punning" poorly).
- **Nothing in the vocabulary changes.** Terms keep their identifiers and files; the ontology is added
  next to them. Term ids can't contain `/`, so `<base_iri>ontology/…` can never clash with a term.
- **`pallet` and `Pallet` can both exist.** They are in different folders, so their files don't clash
  on Windows and macOS. Ids that differ only in upper/lower case stay refused within each namespace.
- **Different people, different parts.** A `CODEOWNERS` file can give the `_ontology/` folders to
  ontology engineers while stewards keep the terms, and the website can show the ontology separately.

The namespace `<base_iri>ontology/` will be the default, with a setting to choose another. Which
property links a class to its concept is decided when OWL support is built.

Until then, `termloom tidy` leaves classes, properties and other resources where they are and lists
them; it doesn't touch `_ontology.ttl` or `_ontology/`, and `termloom layout` doesn't either.
