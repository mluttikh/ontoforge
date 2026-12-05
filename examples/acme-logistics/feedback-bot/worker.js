// termloom feedback bot: turns feedback from the website into a GitHub issue, so domain experts
// don't need a GitHub account. Runs as a Cloudflare Worker (see README.md); the same module also
// runs under Node for tests and local development (dev.mjs).
//
// Configuration (wrangler.toml [vars] and secrets):
//   GITHUB_REPO        owner/name of the vocabulary repository
//   GITHUB_API_URL     REST API address: https://api.github.com (default), https://api.<company>.ghe.com,
//                      or https://<your-server>/api/v3 for GitHub Enterprise Server
//   BASE_IRI           only terms under this IRI are accepted
//   ONTOLOGY_IRI       ... and classes and properties under this one (default: BASE_IRI + "ontology/")
//   ALLOWED_ORIGINS    comma-separated origins of the website, e.g. https://owner.github.io
//   Log in as a GitHub App (recommended; see README.md):
//   GITHUB_APP_ID               the app's ID
//   GITHUB_APP_PRIVATE_KEY      secret: the app's private key (PEM)
//   GITHUB_APP_INSTALLATION_ID  optional; found automatically from GITHUB_REPO
//   or with a personal token:
//   GITHUB_TOKEN       secret: fine-grained token with "Issues: read and write" on GITHUB_REPO
//   TURNSTILE_SECRET   optional secret: enables Cloudflare Turnstile verification
//   GITHUB_CLIENT_ID, GITHUB_CLIENT_SECRET: optional, "Sign in with GitHub" for the editor (see auth.js)
//   DRY_RUN            "true": return the issue that would be created instead of creating it

import { githubToken } from "./github-app.js";
import { handleAuth } from "./auth.js";

const LIMITS = { short: 200, long: 4000, body: 20000 };
const MIN_SECONDS = 3; // humans need longer than this to fill in the form
const MAX_SECONDS = 7 * 24 * 3600; // a form left open for a week is reloaded first

// The fields of each form, in the order and with the labels of the GitHub issue forms, so
// issues look the same whichever way they arrive and the triage workflow reads both.
export const FORMS = {
  comment: {
    title: (label) => `[comment] ${label}`,
    labels: ["feedback", "comment"],
    fields: [
      ["concept", "Term", "short"],
      ["current", "Current definition", "long"],
      ["verdict", "Is the current description right?", "short", true],
      ["comment", "Your comment", "long", true],
    ],
  },
  change: {
    title: (label) => `[change] ${label}`,
    labels: ["feedback", "change"],
    fields: [
      ["concept", "Term", "short"],
      ["current", "Current definition", "long"],
      ["field", "What should change?", "short", true],
      ["proposed", "Your suggestion", "long", true],
      ["why", "Why?", "long"],
    ],
  },
  new: {
    title: (label) => `[new term] under ${label}`,
    labels: ["feedback", "new-term"],
    fields: [
      ["parent", "Broader term", "short"],
      ["label", "Name of the new term", "short", true],
      ["definition", "What does it mean?", "long", true],
      ["synonyms", "Other names people use", "short"],
      ["example", "Example or source", "long"],
    ],
  },
  // A verdict in a review campaign (reviews/<name>.yaml); same layout as .github/ISSUE_TEMPLATE/review.yml.
  review: {
    title: (label) => `[review] ${label}`,
    labels: ["feedback", "review"],
    fields: [
      ["review", "Review", "short", true],
      ["concept", "Term", "short"],
      ["verdict", "Verdict", "short", true],
      ["comment", "Comment", "long"],
    ],
    check(values) {
      if (!/^[a-z0-9][a-z0-9-]{0,40}$/.test(String(values.review || ""))) throw new InputError("Unknown review.");
      if (!VERDICTS.includes(values.verdict)) throw new InputError("Please choose a verdict.");
      if (values.verdict !== "Looks good" && !String(values.comment || "").trim()) {
        throw new InputError("Please say what should change.");
      }
    },
  },
};

const VERDICTS = ["Looks good", "Needs a change", "Not sure"];

class InputError extends Error {}

function clean(value, kind) {
  let s = String(value ?? "").replace(/\r\n?/g, "\n").replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/g, "").trim();
  if (kind === "short") s = s.replace(/\s+/g, " ");
  if (s.length > LIMITS[kind]) throw new InputError("Your text is too long. Please shorten it.");
  // Don't let website visitors notify GitHub users: "@name" becomes "@​name".
  return s.replace(/@(?=[A-Za-z0-9])/g, "@​");
}

function corsHeaders(request, env) {
  const origin = request.headers.get("Origin") || "";
  const allowed = String(env.ALLOWED_ORIGINS || "").split(",").map((o) => o.trim()).filter(Boolean);
  const headers = { Vary: "Origin" };
  if (allowed.includes(origin) || allowed.includes("*")) {
    headers["Access-Control-Allow-Origin"] = origin || "*";
    headers["Access-Control-Allow-Methods"] = "POST, OPTIONS";
    headers["Access-Control-Allow-Headers"] = "Content-Type";
    headers["Access-Control-Max-Age"] = "86400";
  }
  return { headers, allowed: "Access-Control-Allow-Origin" in headers };
}

function json(status, data, headers) {
  return new Response(JSON.stringify(data), { status, headers: { ...headers, "Content-Type": "application/json" } });
}

/** Build the GitHub issue (title, body, labels) from a submitted form. Throws InputError. */
export function buildIssue(data, env) {
  const form = FORMS[data.kind];
  if (!form) throw new InputError("Unknown kind of feedback.");
  const base = String(env.BASE_IRI || "");
  const term = String(data.term || "");
  const onto = base && String(env.ONTOLOGY_IRI || base + "ontology/");
  const known = (ns) => ns && term.startsWith(ns) && /^[A-Za-z0-9][A-Za-z0-9_\-.]*$/.test(term.slice(ns.length));
  if (!known(onto) && !known(base)) {
    throw new InputError("This feedback is not about a known term.");
  }
  const label = clean(data.label, "short") || term.slice(base.length);
  const values = { ...(data.fields || {}), concept: `${label} (${term})`, parent: `${label} (${term})`, current: data.current };
  if (form.check) form.check(values);
  const sections = [];
  for (const [id, heading, kind, required] of form.fields) {
    const value = clean(values[id], kind);
    if (required && !value) throw new InputError(`Please fill in "${heading}".`);
    sections.push(`### ${heading}\n\n${value || "_No response_"}`);
  }
  for (const [id, heading] of [["page", "Page"], ["version", "Version"]]) {
    sections.push(`### ${heading}\n\n${clean(data[id], "short") || "_No response_"}`);
  }
  const name = clean(data.name, "short");
  // The hidden marker tells the triage workflow that the sender has no GitHub account.
  sections.push(`---\n_Sent from the website${name ? ` by ${name}` : ""}, without a GitHub account. ` +
    "Reply here; the sender is not notified, so they may check back on this page._\n<!-- termloom:website-form -->");
  const body = sections.join("\n\n");
  if (body.length > LIMITS.body) throw new InputError("Your feedback is too long. Please shorten it.");
  return { title: form.title(label), body, labels: form.labels };
}

async function verifyTurnstile(token, ip, secret, fetchImpl) {
  const form = new FormData();
  form.append("secret", secret);
  form.append("response", String(token || ""));
  if (ip) form.append("remoteip", ip);
  const r = await fetchImpl("https://challenges.cloudflare.com/turnstile/v0/siteverify", { method: "POST", body: form });
  const result = await r.json().catch(() => ({}));
  return result.success === true;
}

export async function handle(request, env, fetchImpl = fetch) {
  const { headers, allowed } = corsHeaders(request, env);
  if (request.method === "GET" && new URL(request.url).pathname.startsWith("/auth/")) {
    return handleAuth(request, env, fetchImpl, headers);
  }
  if (request.method === "OPTIONS") return new Response(null, { status: allowed ? 204 : 403, headers });
  if (request.method !== "POST") return json(405, { ok: false, error: "Use POST." }, headers);
  if (!allowed) return json(403, { ok: false, error: "This website may not send feedback here." }, headers);

  let data;
  try {
    const text = await request.text();
    if (text.length > LIMITS.body * 2) throw new InputError("Your feedback is too long.");
    data = JSON.parse(text);
  } catch (e) {
    return json(400, { ok: false, error: e instanceof InputError ? e.message : "Could not read the form." }, headers);
  }

  // Spam traps: a hidden field that only bots fill in, and forms sent within seconds of opening.
  // Bots get a normal-looking answer so they don't adapt.
  const started = Number(data.started);
  const elapsed = (Date.now() - started) / 1000;
  const plausible = started > 0 && elapsed >= MIN_SECONDS && elapsed < MAX_SECONDS;
  if (data.website || !plausible) return json(200, { ok: true, url: null }, headers);

  if (env.TURNSTILE_SECRET) {
    const ip = request.headers.get("CF-Connecting-IP") || "";
    if (!(await verifyTurnstile(data.turnstile, ip, env.TURNSTILE_SECRET, fetchImpl))) {
      return json(403, { ok: false, error: "The spam check failed. Please reload the page and try again." }, headers);
    }
  }

  let issue;
  try {
    issue = buildIssue(data, env);
  } catch (e) {
    if (e instanceof InputError) return json(400, { ok: false, error: e.message }, headers);
    throw e;
  }
  if (String(env.DRY_RUN) === "true") return json(200, { ok: true, url: null, dryRun: true, issue }, headers);

  const api = String(env.GITHUB_API_URL || "https://api.github.com").replace(/\/+$/, "");
  let token;
  try {
    token = await githubToken(env, api, fetchImpl);
  } catch (e) {
    console.log(String(e && e.message || e));
    return json(502, { ok: false, error: "Your feedback could not be saved right now. Please try again later." }, headers);
  }
  const r = await fetchImpl(`${api}/repos/${env.GITHUB_REPO}/issues`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "termloom-feedback-bot",
      "Content-Type": "application/json",
    },
    body: JSON.stringify(issue),
  });
  if (!r.ok) {
    console.log(`GitHub answered ${r.status}: ${(await r.text()).slice(0, 500)}`);
    return json(502, { ok: false, error: "Your feedback could not be saved right now. Please try again later." }, headers);
  }
  const created = await r.json();
  return json(201, { ok: true, url: created.html_url, number: created.number }, headers);
}

export default {
  fetch: (request, env) => handle(request, env),
};
