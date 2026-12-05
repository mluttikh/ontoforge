# Publish and preview

## The official website

The website is rebuilt and published whenever something is merged into `main` (the **Publish
website** workflow). There is nothing to do by hand. A merged change is usually online within two
minutes; the workflow's run under **Actions** shows the progress.

The website has:

- a home page with the modules, and a page per module with its terms as a tree;
- a page per term: names in all languages, definition, example, broader, narrower and related terms,
  status, its history on GitHub, and the feedback buttons;
- the [review campaigns](reviews.md);
- downloads of the whole vocabulary: Turtle, JSON-LD and CSV, and the SHACL rules.

## Previews of pull requests

Every pull request gets its own copy of the website at `<website>/preview/pr-<number>/`, linked from a
comment on the pull request and updated with every push. See [Previews](../../concepts/previews.md).
The preview is removed when the pull request is closed.

## Building it yourself

```bash
termloom build                                  # into dist/site/
termloom serve                                  # build and open it
termloom build --preview-base origin/main       # a preview of your changes since main
```

## When publishing fails

Run `termloom doctor`. The usual cause in companies is a branch rule that doesn't let workflows
update the `gh-pages` branch; [Company GitHub](../admins/company-github.md#branch-rules-rulesets)
explains the options.
