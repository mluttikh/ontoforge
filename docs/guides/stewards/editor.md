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

## On your computer

```bash
termloom edit              # or: termloom edit green-bean
```

The same editor opens at `http://127.0.0.1:8001` and saves straight into the project's files. Commit
and push as usual.

## What the editor can't do yet

Change module settings, move terms between modules, or delete terms (set the status to *deprecated*
instead; see [Statuses](../../concepts/statuses.md)). Files the editor can't show as a form, such as
SHACL rules, are read-only.
