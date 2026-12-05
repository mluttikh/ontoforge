# Changelog

termloom is in early development. It has no releases yet: install it from the `main` branch. Until
1.0, settings and commands may still change; this page says when they do.

## Unreleased

### Added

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

- `termloom diff` outside a Git repository explains what to do instead of showing a traceback.
- Every command option has a help text.
