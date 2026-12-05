# Acme Logistics Vocabulary

Shared terms for shipping and warehousing at Acme Logistics, a fictional company used to demonstrate ontoforge.

This repository is the single source of truth for the vocabulary. It is stored as Turtle (RDF)
files, one term per file, and published as a website where anyone can browse it and give feedback.

## For domain experts

Open the website, find a term and use the buttons **Comment**, **Suggest a change** or
**Propose a narrower term**. No technical knowledge is needed.

## For maintainers

```bash
pip install "ontoforge @ git+https://github.com/mluttikh/ontoforge"
ontoforge add-module <id> --title "Title" --steward @github-user
ontoforge add --module <id> --label "Term" --definition "..."
ontoforge import-csv glossary.csv --module <id>
ontoforge fmt && ontoforge validate
ontoforge serve                  # build the website and open it locally
```

## Setting up GitHub (once)

1. Create the repository on GitHub and push this folder to it.
2. Run `ontoforge setup-github` (needs the GitHub CLI `gh`, logged in). It creates the labels the
   feedback forms use and enables GitHub Pages with "GitHub Actions" as the source.
3. Set `site.url` in `ontology.yaml` to the published address, e.g. `https://<owner>.github.io/<repo>/`.

Every change goes through a pull request. The checks format, validate and summarise the change in
plain language; merging publishes the website. See `AGENTS.md` for the conventions.
