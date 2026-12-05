# termloom

A Git-native toolkit for building a shared vocabulary or ontology with people who are **not**
ontology experts. The ontology lives in a Git repository as clean, reviewable Turtle (RDF) files;
termloom formats, validates and publishes it as a static website where domain experts can browse
terms and give feedback with one click.

It implements the foundation (Phase 0) of the plan in the research report: repository conventions,
a canonical Turtle formatter, plain-language validation, a label-level change summary for pull
requests, a static website with feedback buttons, and GitHub workflows that tie it together.

## Try the demo

```bash
uv sync                                   # or: pip install -e .   (or: pip install "termloom @ git+https://github.com/mluttikh/termloom")
cd examples/acme-logistics                # a fictional logistics company, 39 terms, English and Dutch
uv run termloom validate
uv run termloom serve                    # builds the site and opens it in your browser
```

## Start your own ontology

```bash
termloom init my-vocabulary --title "My Company Vocabulary" \
    --base-iri https://data.example.com/def/ --prefix ex --repo my-org/my-vocabulary
cd my-vocabulary
termloom add-module products --title "Products" --stage vocabulary --steward @jane
termloom import-csv glossary.csv --module products     # or add terms one by one:
termloom add --module products --label "Bundle" --definition "A product sold as a set of other products."
termloom fmt && termloom validate && termloom serve
```

Push the folder to GitHub and run `termloom setup-github` (creates the feedback labels and enables
GitHub Pages); the workflows do the rest. Live demo: https://mluttikh.github.io/acme-logistics-demo/
(source: https://github.com/mluttikh/acme-logistics-demo).

## Commands

| Command | What it does |
| --- | --- |
| `init` | Create a repository: `ontology.yaml`, SHACL rules, issue forms, workflows, `AGENTS.md` |
| `add-module` | Add a module (a SKOS concept scheme) with its own folder, steward and maturity stage |
| `add` | Add one term (one file per term) |
| `import-csv` | Import a spreadsheet; columns `id, module, label, definition, broader, synonyms, related, status, example, see_also, replaced_by`, plus `label@nl`, `definition@nl`, `synonyms@nl` for other languages |
| `fmt [--check]` | Rewrite Turtle canonically: same graph, same bytes, so diffs stay small |
| `validate` | SHACL rules plus SKOS quality checks (duplicate names, loops, unknown links, orphans), reported in plain language; `--format github/markdown/json` |
| `diff --base origin/main` | Summarise a change by term name, for pull-request comments |
| `edit [TERM]` | Open the editor in your browser (tree, term form, table); saves to the project's files |
| `merge` / `split FILE` | One file with all terms, for Protégé, TopBraid or VocBench, and back into the term files (see below) |
| `layout MODULE by-letter\|flat` | Arrange a module's term files in sub-folders by first letter (for modules near GitHub's 1,000 files per folder), or back |
| `build` / `serve` | Generate the static website (works from `file://` too) |
| `build --preview-base origin/main` | Build a preview of proposed changes: a banner, a "what changed" page, badges and before/after on changed terms |
| `pages publish/remove/url` | Put the website, or a pull request's preview under `preview/pr-N/`, on the `gh-pages` branch |
| `doctor` | Check the repository's GitHub settings (Pages, branch rules, Actions policy, labels, runners, bot) and explain what to change or whom to ask |
| `setup-github` | Create the feedback labels, set up GitHub Pages and store the site's address (uses `gh`) |
| `review list/sync` | Review campaigns: list them, or open, update and close their tracking issues |
| `triage ISSUE.md [--apply N]` | Find the term and steward behind a feedback issue; `--apply` labels, assigns and replies |
| `comment N --marker NAME` | Create or update a bot comment on an issue or pull request (used by the workflows) |

## Company GitHub

termloom works on GitHub.com, GitHub Enterprise Cloud (also with managed users and data residency on
`ghe.com`) and GitHub Enterprise Server, wherever GitHub Pages is available: set `github.host`, or
use `termloom init --host`. Workflows need no GitHub CLI and use only GitHub's own actions; the
website is published with commits signed by GitHub and without force pushes, so common branch
rulesets are fine; runners, package index and version are repository variables; the feedback bot
can log in as a GitHub App. `termloom doctor` checks a repository's settings and says what to ask
the administrators. See
[docs/company-github.md](docs/company-github.md), including a checklist for GitHub administrators.

## Repository conventions

- `vocab/<module>/<id>.ttl`: one term per file; ids never change. Ids that differ only in upper/lower case
  are refused (`validate`, `add`, `import-csv` and the editor): on Windows and macOS they would be the same file.
- A large module can use `layout: by-letter` (`vocab/<module>/<letter>/<id>.ttl`): GitHub shows at most 1,000
  files per folder, so `validate` warns from 800 files and `termloom layout <module> by-letter` moves them
  (with `git mv`, so history is kept). Ids and IRIs don't change.
- Only `skos:broader` is stored; narrower links and top terms are derived when publishing, so a change touches one file.
- Status per term with `adms:status`: draft, approved, deprecated, withdrawn.
- `shapes/`: SHACL rules; their `sh:message` texts are what contributors see.
- Note: the formatter rewrites files from the graph, so comments in `.ttl` files are not kept. Use `skos:editorialNote` or `rdfs:comment` instead.

## Feedback flow

Every term page has three buttons: *Comment or ask a question*, *Suggest a change*, *Propose a
narrower term*. Each opens a GitHub issue form with the term, its current definition and the
site version filled in. The `feedback-triage` workflow labels the issue with its module, assigns the
steward and thanks the contributor. A pull request then gets a plain-language change summary
from the `ontology-checks` workflow; merging republishes the site.

**Accepting a suggestion.** For a suggested change (definition, name, synonyms, broader or related
terms) or a proposed new term, the steward doesn't retype anything: they add the label **`accepted`**
to the issue, after editing the suggestion in the issue if needed. The `accept-suggestion` workflow
then makes the change on the branch `suggestion/issue-<n>`, opens a pull request with before and after
that closes the issue when merged, and starts the checks and the preview on it. The commit is signed
by GitHub and credits the person who made the suggestion as co-author (or names them, when they used
the website without an account). A renamed term keeps its old name as a synonym; a new term starts as
a draft. If a suggestion can't be applied automatically (a translation, a vague text, a broader term
that would make a loop, a name that already exists), the issue says why and the label is removed.
Only people with write access can accept. If the organisation doesn't let workflows open pull requests,
the issue gets a link that opens the pull request with one click instead.

**Previews of proposed changes.** Every pull request gets its own preview website at
`<site>/preview/pr-<number>/`, linked from a comment on the pull request. It opens on a "what
changes" page (new, changed and removed terms, with only the changed words marked), shows badges and
before/after on the changed terms, and its feedback buttons lead to the pull request's discussion.
The preview is removed when the pull request is closed. Pull requests from forks get no preview,
because their workflows may not write to the repository.

**Without a GitHub account.** Every new project also gets `feedback-bot/`, a small Cloudflare
Worker (free plan). Deploy it and set `feedback.endpoint` in `ontology.yaml`: the buttons then
open a short form on the page itself, and the bot files the issue in the same layout as the GitHub
forms. Spam protection: a hidden trap field, a minimum fill-in time, only your own website may
post, length limits, defused `@mentions`, and optional Cloudflare Turnstile. See
`feedback-bot/README.md`; `node dev.mjs` runs it locally without any account.

## The editor

A form-based editor for people who don't want to see RDF, following the plan in the research report:

- **Screens:** the module's terms as a tree with search; a form per term (name, synonyms, definition,
  example, scope, broader and related terms with search-as-you-type, translations, status, links,
  and the resulting Turtle for engineers); a table to change many terms at once; a list of changes.
- **Checks while typing:** missing name or definition, duplicate names in a module, identifier
  clashes, loops in the hierarchy, related terms in the same branch, malformed links. CI still runs
  the full validation.
- **Locally:** `termloom edit` serves it on `127.0.0.1` and writes straight into the files.
- **On the website** (`<site>/edit/`, and *Edit this term* on every term page): people sign in with
  GitHub; the first save creates their branch `edit/<user>-<time>`, every save is a commit on it
  (signed by GitHub, so rules that require signed commits are fine),
  and *Submit for review* opens a pull request, which gets the change summary, the checks and a
  preview website. Sign-in uses an access token, or *Sign in with GitHub* through the feedback bot
  (`feedback-bot/README.md`).
- **Same bytes as `termloom fmt`:** the browser has its own Turtle writer
  (`src/termloom/editor/turtle.js`), tested against the Python formatter on every file, so saves
  never fail the format check. Files the editor can't represent (blank nodes, such as SHACL shapes)
  stay read-only.
- **No lost work:** forms load the latest version of a file, and a save is refused if someone
  changed the term in the meantime. Opening and saving a term without changes changes nothing.

Not yet: editing module settings, moving terms between modules, deleting terms (deprecate them
instead), and contributions from people without write access (forks).

## Working in Protégé or another ontology tool

Tools like Protégé, TopBraid and VocBench edit one file, not a folder of term files. For them:

```bash
termloom merge -o ~/fleet.ttl --module fleet   # all terms of the module in one file, as stored
# ... edit in the tool; save as Turtle or RDF/XML ...
termloom split ~/fleet.ttl --module fleet --dry-run   # what would change
termloom split ~/fleet.ttl --module fleet             # rewrites only the terms that changed
```

`split` adds a file for each new term (in the module of its `skos:inScheme`), turns `skos:narrower`
into `skos:broader` on the narrower term, and leaves out what the tool adds on its own (an ontology
header, `owl:NamedIndividual`, declarations of SKOS's terms). If anything can't be placed it changes
nothing and says why. Terms removed in the tool keep their file unless you pass `--allow-delete`
(approved terms should be deprecated rather than deleted). Commit the result and open a pull request
as usual. The merged file must not be saved inside the project (except in `dist/`), or it would be
read as part of the vocabulary.

## Review campaigns

A steward asks experts to check a set of terms by a deadline. Add `reviews/<name>.yaml`:

```yaml
title: Warehousing terms, first review
description: Before we approve these terms, please check that each means what you'd expect.
deadline: 2027-01-31
reviewers: ["@alice", "@bob"]   # optional; mentioned in the tracking issue
terms:
  module: warehousing           # any of: module, status (e.g. draft), ids: [picking, packing]
```

Push it, and:

- the website gets a **Reviews** page and a page per campaign listing every term with
  **Looks good** / **Needs a change** buttons; terms under review show a banner. Buttons open the
  GitHub issue form, or the on-page form when the feedback bot is set up. Visitors see which terms
  they have answered (remembered on their device).
- the `review-campaigns` workflow opens a **tracking issue** that mentions the reviewers and shows a
  progress table per term. After the deadline (or `closed: true`) it closes it with a summary.
- each verdict is its own small issue. Triage counts it in the table; a plain *Looks good* is thanked
  and closed, while *Needs a change* and *Not sure* go to the module steward like other feedback.
  A GitHub user's latest verdict on a term replaces their earlier ones.

`termloom validate` checks campaign files (unknown terms, modules, statuses, dates).

## Development

```bash
uv sync && uv run pytest
(cd src/termloom/templates/project/feedback-bot && node --test)   # the Python tests also run the editor's JS
```

## Roadmap

Next steps from the report: OWL classes and properties as one file per module next to the term
files (the hybrid layout), contributions through forks for people without write access, module settings and drag-and-drop in the editor, then AI suggestions (definitions, parents for unplaced terms) and the later maturity stages (metadata fields, ontology classes).
