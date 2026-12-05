# Acme Logistics Vocabulary

Shared terms for shipping and warehousing at Acme Logistics, a fictional company used to demonstrate termloom.

This repository is the single source of truth for the vocabulary. It is stored as Turtle (RDF)
files, one term per file, and published as a website where anyone can browse it and give feedback.

## For domain experts

Open the website, find a term and use the buttons **Comment**, **Suggest a change** or
**Propose a narrower term**. No technical knowledge is needed.

## For maintainers

```bash
pip install "termloom @ git+https://github.com/mluttikh/termloom"
termloom add-module <id> --title "Title" --steward @github-user
termloom add --module <id> --label "Term" --definition "..."
termloom import-csv glossary.csv --module <id>
termloom fmt && termloom validate
termloom serve                  # build the website and open it locally
```

## Setting up GitHub (once)

1. Create the repository on GitHub and push this folder to it.
2. Run `termloom setup-github` (needs the GitHub CLI `gh`, logged in). It creates the labels the
   feedback forms use and serves GitHub Pages from the `gh-pages` branch, where the workflows put
   the website and a preview of every pull request.
3. Commit the change to `ontology.yaml`: `setup-github` stores the website's address in `site.url`.
4. Run `termloom doctor` to check that everything is in place; it explains what to change, and what
   to ask your GitHub administrators.

On company GitHub (Enterprise Cloud, `ghe.com` or your own server) see
<https://github.com/mluttikh/termloom/blob/main/docs/company-github.md>: which branch rules work,
runner and package settings, and a checklist for the GitHub administrators.

Every change goes through a pull request. The checks format, validate and summarise the change in
plain language, and a preview website shows the proposal to reviewers; merging publishes the website. See `AGENTS.md` for the conventions.
