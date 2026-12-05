# Changelog

termloom is in early development. It has no releases yet: install it from the `main` branch. Until
1.0, settings and commands may still change; this page says when they do.

## Unreleased

### Added

- **`termloom tidy`** puts hand-written files in the standard [file structure](concepts/file-structure.md):
  every term in its own file, every module's scheme in `_scheme.ttl`. Optional; `--check` for CI.
- **Documentation website** (this site), with a tutorial that is tested on every change and reference
  pages generated from the code.
- **Accepting suggestions:** the label `accepted` on a suggested change or proposed term makes a pull
  request with the change (`termloom suggestion apply`).
- **Protégé and other tools:** `termloom merge` and `termloom split`.
- **Large modules:** `layout: by-letter` and `termloom layout`; `validate` warns about folders near
  GitHub's limit of 1,000 files.
- **Case clashes:** identifiers that differ only in upper/lower case are refused.
- **Company GitHub:** GitHub Enterprise Cloud and Server, `termloom doctor`, signed commits through the
  API, company variables, a GitHub App for the feedback bot.
- **The editor** on the website and on your computer (`termloom edit`).
- **Previews** of pull requests, **review campaigns**, the **feedback bot**.
- The foundation: project layout, `init`, `add`, `import-csv`, `fmt`, `validate`, `diff`, `build`,
  `serve`, the workflows and issue forms.

### Changed

- Files with several terms: `add`, `import-csv`, the editor and proposed new terms find terms in any
  file, so they no longer add a term twice, and never overwrite a file that holds other terms.
  `termloom layout` leaves such files where they are instead of treating them as one term.
- New term identifiers can't start with `_` or contain `/`: names starting with `_` in a module folder
  are reserved for module-level files and folders (`_scheme.ttl`; for OWL later `_ontology.ttl` and
  `_ontology/`). See [Towards a full ontology](concepts/file-structure.md#towards-a-full-ontology).
- `termloom diff` outside a Git repository explains what to do instead of showing a traceback.
- Every command option has a help text.
