# Feedback bot

Lets domain experts give feedback from the website **without a GitHub account**. The website's
feedback buttons open a short form; this bot receives it and creates a GitHub issue that looks
exactly like one from the GitHub issue forms, so triage and stewards handle both the same way.

It is a small [Cloudflare Worker](https://developers.cloudflare.com/workers/) (the free plan is
plenty). Without it, the buttons simply open GitHub's own forms.

## Try it locally (no accounts needed)

```bash
node dev.mjs                          # dry run on http://localhost:8787: shows the issue, creates nothing
```

In another terminal, from the repository root:

```bash
termloom serve                        # with feedback.endpoint: "http://localhost:8787" in ontology.yaml
```

Open a term, send feedback, and watch the issue text appear in the first terminal.

## Deploy

1. **Create a GitHub token** that can only create issues in this repository: GitHub → Settings →
   Developer settings → Fine-grained tokens → Generate new token. Repository access: *Only select
   repositories* → this one. Permissions: *Issues: Read and write*. Nothing else.
2. **Check `wrangler.toml`**: `GITHUB_REPO`, `GITHUB_API_URL`, `BASE_IRI` and `ALLOWED_ORIGINS`
   (the website's address without a path, e.g. `https://owner.github.io`; for a privately
   published site, the origin of `site.url` in `ontology.yaml`).
3. **Deploy** (needs a free Cloudflare account and Node.js):
   ```bash
   npx wrangler login
   npx wrangler secret put GITHUB_TOKEN      # paste the token
   npx wrangler deploy                       # prints the bot's address, e.g. https://....workers.dev
   ```
4. **Turn it on**: put that address in `ontology.yaml` under `feedback.endpoint`, commit and push.
   The website is rebuilt with the form.

## Spam protection

- A hidden field that only bots fill in, and a minimum time to fill in the form. Bots get a normal
  "thank you" so they don't adapt.
- Only the website's own address (`ALLOWED_ORIGINS`) may send feedback, and only about terms
  under `BASE_IRI`. Texts are length-limited, and `@mentions` are defused so visitors can't
  notify GitHub users.
- Optional, recommended for public sites: [Cloudflare Turnstile](https://developers.cloudflare.com/turnstile/),
  a privacy-friendly check that usually needs no clicks. Create a widget for the website's domain,
  run `npx wrangler secret put TURNSTILE_SECRET` with its secret key, and put its site key in
  `ontology.yaml` under `feedback.turnstile_site_key`.

The token can only create and edit issues in one repository, so a leak can at worst create spam
issues; revoke it on GitHub and set a new one.

## Privacy

Feedback is published as a public GitHub issue (in a public repository). The form says so, asks
for no e-mail address, and the name field is optional. The bot stores nothing itself.

## Tests

```bash
node --test
```
