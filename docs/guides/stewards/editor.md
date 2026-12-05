# Use the editor

The editor changes terms through forms: no Turtle, no Git. It runs on the website and on your own
computer.

## On the website

Open `<website>/edit/`, or click **Edit this term** on a term page.

1. **Sign in.** Either click *Sign in with GitHub* (when the [feedback bot](../admins/feedback-bot.md)
   offers it), or paste a fine-grained access token with *Contents* and *Pull requests: read and write*
   on the repository. You need write access to the repository.
2. **Edit.** Pick a module and a term in the tree, or search. The form has the name, synonyms,
   definition, example, scope note, broader and related terms (type to search), translations, status
   and links. To change many terms at once, for example to approve them, use the **table**.
3. **Save.** Your first save creates your own branch, `edit/<you>-<time>`; every save is a commit on it.
   Nothing changes on the website yet.
4. **Submit for review.** This opens a pull request with all your saves. It gets the checks and a
   [preview](../../concepts/previews.md); when it is merged, the website is updated.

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

## Undo saved changes

**Changes** lists the terms you changed, added, moved or deleted. **Undo** next to one puts back its
official version (on your computer: the version of Git's last commit). For a moved term, it puts back
both files. Undo is itself a save, so it is part of your changes until they are submitted.

## On your computer

```bash
termloom edit              # or: termloom edit green-bean
```

The same editor opens at `http://127.0.0.1:8001` and saves straight into the project's files. Commit
and push as usual.

## What the editor can't do

Change module settings, or edit classes and properties of the [ontology](../engineers/ontology.md).
SHACL rules are read-only. Statements the form doesn't show, such as notes or blank nodes written by
hand, are kept as they are when you save.
