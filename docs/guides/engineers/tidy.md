# Tidy hand-written files

If you write Turtle by hand, you may have files with several terms in them, or terms in files named
after something else. That works (see [File structure](../../concepts/file-structure.md)).
When you want termloom's standard structure, one file per term, `termloom tidy` makes it for you.

## See what would change

```bash
termloom tidy --dry-run
```

```text
Would add vocab/beans/dark-roast.ttl
Would add vocab/beans/light-roast.ttl
Would remove vocab/beans/roasts.ttl (its statements moved to other files)
```

## Tidy

```bash
termloom tidy
termloom validate
git status          # tidy staged the moves, new files and removals
```

Commit the result and open a pull request as usual. The change summary on the pull request shows no
changed terms, because only the files changed; the exception is narrower links, which show up as
broader links added to the narrower terms (see below).

## What `tidy` does

- **Every term goes to its own file**, `<module>/<id>.ttl` (following the module's
  [layout](large-modules.md)), with its blank nodes. Its module is its `skos:inScheme`.
- **Every module's scheme goes to `<module>/_scheme.ttl`**, including statements about it found in
  other files.
- **A term described in several files** is brought together in its own file.
- **History is kept where possible:** a file whose content all goes to one new place is moved with
  `git mv`. A file with several terms is split; Git can't follow history through a split, so the new
  files start their history here. A file named after one of its terms keeps that term (and its history).
- **Only the place changes, not the content**, with one exception from the
  [standard](../../concepts/file-structure.md): `skos:narrower` and `skos:hasTopConcept` are stored as
  `skos:broader` and `skos:topConceptOf` on the term.
- **Only files whose statements change are written.** It doesn't reformat other files; that is
  `termloom fmt`.

Classes and properties go to `<module>/_ontology/<Id>.ttl` by their `rdfs:isDefinedBy`, with their
rules, and axioms about several classes to the module's `_ontology.ttl` (see
[Classes and properties](../../concepts/file-structure.md#classes-and-properties)).

What it leaves where it is, and lists under *Left where they are*: anything that isn't a term, class,
property or module; terms without a module or in two modules; classes and properties without a module
or outside the ontology's namespace; terms whose identifier isn't under the project's `base_iri`; and
an `owl:Ontology` header, which termloom makes from `ontology.yaml` instead.

It changes nothing at all, and says why, when a file can't be read, when a blank node is shared by
terms that belong in different files, or when two terms would get files whose names differ only in
upper/lower case.

## One module at a time

```bash
termloom tidy --module beans --dry-run
```

## Keep it tidy

To make the standard structure a rule for your project, add a step to
`.github/workflows/ontology-checks.yml`, next to the format check:

```yaml
      - name: Check the file structure
        run: termloom tidy --check
```

`--check` shows what would change and fails if anything would. Leave it out if your team prefers to
write files its own way.
