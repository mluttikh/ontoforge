# Contributing

termloom is developed at <https://github.com/mluttikh/termloom>. Issues and pull requests are welcome.

## Set up

```bash
git clone https://github.com/mluttikh/termloom && cd termloom
uv sync
uv run pytest                                                       # also runs the editor's JavaScript tests
(cd src/termloom/templates/project/feedback-bot && node --test)     # the feedback bot
```

## The documentation

The site is built with [Zensical](https://zensical.org/) from `docs/`, configured in `zensical.toml`.

```bash
uv run --group docs zensical serve            # http://localhost:8000, reloads on changes
uv run --group docs zensical build --strict   # as CI does: warnings fail the build
```

The pages in `docs/reference/` (except `index.md`) are **generated** from the code: the command
parser's help texts, `SETTINGS` in `config.py`, `RULES` in `validate.py`, the workflow and issue form
templates, and the labels. Don't edit them; change the source and run:

```bash
uv run python scripts/docs.py
```

The tests fail when a generated page is out of date, when `validate` can report a rule that `RULES`
doesn't describe, or when `ontology.yaml` has a setting `SETTINGS` doesn't describe.

Commands in the tutorial marked `<!-- test -->` run in the tests too (`<!-- test: fails -->` must fail),
so keep their output in the page in step.

### Style

- Write for the reader's role and task. Domain experts never need to see Turtle or Git.
- Plain words and short sentences; say what to do, not only what is wrong.
- [Diátaxis](https://diataxis.fr/): a tutorial teaches, a guide does one task, a concept explains, the
  reference describes. Don't mix them on one page; link instead.
- Changes to the website or the editor get a [usability test](usability-tests.md) with five new people.
- A change that people notice comes with a line in the [changelog](../changelog.md) and an update to the
  pages it affects.

## Releasing termloom

termloom is published on PyPI by `.github/workflows/publish.yml`, with PyPI's trusted publishing: no
token is stored anywhere. Once, a maintainer:

1. adds a pending publisher on pypi.org (*Your account → Publishing*): project `termloom`, this
   repository, workflow `publish.yml`, environment `pypi`;
2. creates the environment `pypi` in this repository (*Settings → Environments*), ideally with a
   required reviewer.

Then, for each release:

1. set `version` in `pyproject.toml` and move the *Unreleased* part of `docs/changelog.md` under a
   heading with the version and date, in a pull request;
2. after it is merged, tag it and push the tag: `git tag v0.2.0 && git push origin v0.2.0`.

The workflow checks that the tag matches the version, runs the tests, builds, and publishes. Projects
install termloom with `TERMLOOM_SPEC` in their workflows; after the first release on PyPI, that default
can change from the Git address to `termloom`.
