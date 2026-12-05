# Run a review campaign

A review campaign asks a group of experts to check a set of terms by a deadline: for example all
draft terms of a module, before you approve them.

## Start a campaign

Add a file `reviews/<name>.yaml` to the repository (on GitHub: *Add file* → *Create new file*):

```yaml
title: Warehousing terms, first review
description: Before we approve these terms, please check that each means what you'd expect.
deadline: 2027-01-31
reviewers: ["@alice", "@bob"]   # optional; mentioned in the tracking issue
terms:
  module: warehousing           # any of: module, status (e.g. draft), ids: [picking, packing]
```

Commit it (through a pull request, as usual; the checks report mistakes such as an unknown module).
When it is merged:

- the website gets a **Reviews** page, and a page for the campaign listing every term with
  **Looks good** and **Needs a change** buttons. Terms under review show a banner. Visitors see which
  terms they have already answered.
- the **Review campaigns** workflow opens a **tracking issue** that mentions the reviewers and shows a
  table of verdicts per term.

Send the reviewers the campaign's page. [Taking part](../domain-experts.md) explains what they see.

## While it runs

Each verdict is its own small issue. The triage workflow counts it in the tracking issue's table.

- *Looks good* without a comment is thanked and closed.
- *Needs a change* and *Not sure* go to the module's steward like other feedback; handle them as in
  [Handle feedback](feedback.md).
- A person's latest verdict on a term replaces their earlier ones.

## End it

After the deadline the workflow closes the tracking issue with a summary. To end it earlier, add
`closed: true` to the file. Then approve the terms that passed: change their status to *approved* in
the [editor](editor.md)'s table view, several at once.

```bash
termloom review list     # the campaigns, their terms and their state
```
