# Use the editor

The editor changes terms through forms: no Turtle, no Git. It runs on the website and on your own
computer.

## On the website

Open `<website>/edit/`, or click **Edit this term** on a term page.

1. **Sign in.** Either click *Sign in with GitHub* (when the [feedback bot](../admins/feedback-bot.md)
   offers it), or paste a fine-grained access token with *Contents* and *Pull requests: read and write*
   on the repository (and *Issues: read*, to see open feedback). You need write access to the
   repository.
2. **Edit.** Pick a module and a term in the tree, or search. The form has the name, synonyms,
   definition, example, scope note, broader and related terms (type to search), translations, status
   and links. To change many terms at once, for example to approve them, use the **table**.
3. **Save.** What you save is your own **draft**: only you see it, and nothing changes on the
   website yet. (Under the hood, your first save creates a branch, `edit/<you>-<time>`, and every
   save is a commit on it.)
4. **Submit for review.** This opens a pull request with all your saves. It gets the checks and a
   [preview](../../concepts/previews.md); when it is merged, the website is updated.

The top bar says where your changes are, in words: **Published version** (no changes yet),
**Draft · 3 changes**, or **In review · #12**. When changes of yours were accepted in the last two
weeks, the editor says so when you open it.

**Ask experts to review.** Once your changes are in review, *Changes* shows a message with a link to
the preview's *What changes* page, ready to copy into an email or chat. The people you send it to
click **Looks good** or **Needs a change** next to each change, without a GitHub account (with the
[feedback bot](../admins/feedback-bot.md)); their answers appear as comments on your pull request.

**Open feedback.** The tree shows how much open feedback each term or class has, and the form lists
it under *Open feedback*, with links to answer on GitHub. When you submit, the feedback about what
you changed is listed with checkboxes: ticked feedback is closed when your changes are accepted (the
pull request says *Closes #n*), and the sender is told.

**History.** *History* at the bottom of a form lists the earlier changes to it: when, what and by
whom, with your draft's changes marked.

**What the form shows depends on the module's [stage](../../concepts/pipeline.md).** A vocabulary
has names, synonyms, definitions and status; a taxonomy adds the broader term; a thesaurus adds
related terms and links; an ontology gets the *Ontology* tab. A field that a term already uses is
always shown. Pick a module in the sidebar to see its stage and what it still needs for the next one.

The editor checks while you type: a missing name or definition, a name another term in the module
already has, a loop in the hierarchy, related terms in the same branch, malformed links. The pull
request's checks run the full [rules](../../reference/validation-rules.md).

If someone else changed a term while you were editing it, your save is refused and the form shows the
latest version, so no work is overwritten silently.

## Move a term to another module

Choose another **Module** on the form and save. The term keeps its identifier, so links to it keep
working; its file moves to the other module's folder, in one commit, so Git shows it as a move. Its
narrower terms stay where they are: move them one by one if they should go too. A term whose broader
term is in another module is shown at the top of its own module's tree.

## Delete a term

**Delete term…** at the bottom of the form deletes a term that was never approved: one you added, or
one that is still a draft in the official vocabulary. Terms that are approved (or deprecated) can't be
deleted, because others may already use them; set their status to *deprecated* instead (see
[Statuses](../../concepts/statuses.md)). A term that other terms or classes refer to can't be deleted
either: the editor says which ones, so you can change them first.

## Classes and properties

If your project has an [ontology](../engineers/ontology.md), **Ontology** at the top of the sidebar
shows the module's classes as a tree and its properties as a list. They have forms like terms:

- **A class**: its name and definition, the term it models, what it is a kind of, which classes it
  never overlaps with, and its rules. A rule is one line: a property, *at least one*, *only*,
  *exactly*, *at least* or *at most* (with a number), and a class or a kind of value. Rules of
  broader classes are listed below, because they apply too. Rules the form can't show, such as
  "only things that are not a truck", are shown in words and kept as they are.
- **A property**: a *relationship* (it links to things of a class) or a *value* (text, a number, a
  date, ...), which classes it is used for, and its characteristics: *at most one value*,
  *identifies*, *passes along* (transitive), *both ways* (symmetric) and *never both ways*.

Both have other names and a comment, besides the name and definition.

**Files written elsewhere.** Ontologies made in Protégé or another tool often say more than the form
has fields for: a full definition (`owl:equivalentClass` with an expression), keys, property chains,
a second comment. The form lists those under **Also in the file**, in words, and saves them as they
are; you can remove them, but change them in the file or in an ontology tool. Saving changes only what
you changed. Names may be `rdfs:label` or, the SKOS way, `skos:prefLabel` with `skos:altLabel`; the
editor keeps whichever the file uses. A problem that was already in the file, such as a reference to a
class that isn't in the project, is shown as a warning and doesn't stop you from saving.

On a term's form, **Model as a class** starts a class with the term's names and definitions. On a
class, **+ Property** starts a property used for that class. Moving, deleting and undoing work as
for terms.

While you type, the editor checks that the class can still have members. It explains it when not,
for example: *This class can never have members: has shipper must have at least 2 Shipper, and at
most 1.* It also tells you when your change makes another class impossible, such as a narrower
class that inherits a rule. These checks are the same as in `termloom validate` (rule
`unsatisfiable-class`); a full OWL reasoner finds more.

## Undo saved changes

**Changes** lists the terms, classes and properties you changed, added, moved or deleted. **Undo** next to one puts back its
official version (on your computer: the version of Git's last commit). For a moved term, it puts back
both files. Undo is itself a save, so it is part of your changes until they are submitted.

## On your computer

```bash
termloom edit              # or: termloom edit green-bean
```

The same editor opens at `http://127.0.0.1:8001` and saves straight into the project's files. Commit
and push as usual. *History* comes from Git. *Open feedback* shows when the GitHub CLI is signed in
(`gh auth login`) or `GITHUB_TOKEN` is set.

## What the editor can't do

Change module settings, or annotation properties and axioms about several classes at once (such as
`owl:AllDisjointClasses` in a module's `_ontology.ttl`): change those in the files or in
[Protégé](../engineers/protege.md). SHACL rules are read-only. Statements the form doesn't show, such as notes or blank nodes written by
hand, are kept as they are when you save.
