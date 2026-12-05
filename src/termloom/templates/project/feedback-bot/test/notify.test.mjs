// Verdicts on proposed changes, and email notifications for senders who ask for them.
import { test } from "node:test";
import assert from "node:assert/strict";
import { handle, buildIssue, unsubscribeUrl } from "../worker.js";

const ORIGIN = "https://owner.github.io";
const base = { GITHUB_REPO: "owner/vocab", BASE_IRI: "https://example.org/def/", ALLOWED_ORIGINS: ORIGIN, GITHUB_TOKEN: "t" };

function kv() {
  const m = new Map();
  return { m, get: async (k, type) => (m.has(k) ? (type === "json" ? JSON.parse(m.get(k).v) : m.get(k).v) : null),
    put: async (k, v, opts) => { m.set(k, { v, opts }); }, delete: async (k) => { m.delete(k); } };
}
const notifyEnv = () => ({ ...base, SENDERS: kv(), NOTIFY_SECRET: "s3cret", RESEND_API_KEY: "re_x", MAIL_FROM: "Vocab <vocab@example.org>", SITE_TITLE: "Acme" });

const post = (data, path = "/", headers = { Origin: ORIGIN }) => new Request("https://bot.example" + path, {
  method: "POST", headers: { ...headers, "Content-Type": "application/json" }, body: JSON.stringify(data) });
const form = (extra = {}) => ({ kind: "comment", term: "https://example.org/def/parcel", label: "Parcel", started: Date.now() - 60_000,
  fields: { verdict: "It is wrong", comment: "Too vague." }, ...extra });

function fake({ pr = { pull_request: {}, state: "open" } } = {}) {
  const calls = [];
  const impl = async (url, init = {}) => {
    calls.push({ url: String(url), method: init.method, body: init.body ? JSON.parse(init.body) : null });
    if (String(url).endsWith("/issues/12") && init.method === "GET") return pr ? Response.json(pr) : Response.json({}, { status: 404 });
    if (String(url).includes("/comments")) return Response.json({ html_url: "https://github.com/owner/vocab/pull/12#c1" }, { status: 201 });
    if (String(url).includes("resend")) return Response.json({ id: "m1" });
    return Response.json({ html_url: "https://github.com/owner/vocab/issues/7", number: 7 }, { status: 201 });
  };
  return { calls, impl };
}

test("a verdict on a proposal is a comment on its pull request", async () => {
  const gh = fake();
  const r = await handle(post({ kind: "proposal", pull: 12, term: "https://example.org/def/parcel", label: "Parcel", name: "Ann",
    started: Date.now() - 60_000, fields: { verdict: "Needs a change", comment: "Say what size.\n@someone" } }), base, gh.impl);
  assert.equal(r.status, 201);
  assert.deepEqual(await r.json(), { ok: true, url: "https://github.com/owner/vocab/pull/12#c1", number: 12 });
  const c = gh.calls.find((x) => x.url.endsWith("/issues/12/comments"));
  assert.match(c.body.body, /^✏️ \*\*Needs a change\*\* on \*\*Parcel\*\* \(https:\/\/example\.org\/def\/parcel\)\n\n> Say what size\.\n> @​someone/);
  assert.match(c.body.body, /by Ann, without a GitHub account/);
  assert.match(c.body.body, /<!-- termloom:proposal-verdict \{"term":"https:\/\/example\.org\/def\/parcel","verdict":"Needs a change"\} -->/);
  // The proposal as a whole, and checks.
  assert.match(buildIssue({ kind: "proposal", pull: 3, fields: { verdict: "Looks good" } }, base).body, /on the proposal as a whole/);
  assert.throws(() => buildIssue({ kind: "proposal", pull: "x", fields: { verdict: "Looks good" } }, base), /Unknown proposal/);
  assert.throws(() => buildIssue({ kind: "proposal", pull: 3, fields: { verdict: "Needs a change" } }, base), /say what should change/);
  assert.throws(() => buildIssue({ kind: "proposal", pull: 3, fields: { verdict: "Not sure" } }, base), /choose a verdict/);
});

test("verdicts only on open pull requests", async () => {
  const data = { kind: "proposal", pull: 12, started: Date.now() - 60_000, fields: { verdict: "Looks good" } };
  for (const pr of [{ pull_request: {}, state: "closed" }, { state: "open" }, null]) {
    const gh = fake({ pr });
    assert.equal((await handle(post(data), base, gh.impl)).status, 400);
    assert.ok(!gh.calls.some((x) => x.url.includes("/comments")));
  }
});

test("an email address is kept by the bot, never in the issue, and only when notifications are on", async () => {
  const env = notifyEnv();
  const gh = fake();
  const r = await handle(post(form({ email: "ann@example.com", name: "Ann" })), env, gh.impl);
  assert.equal((await r.json()).notify, true);
  const issue = gh.calls[0].body;
  assert.ok(!JSON.stringify(issue).includes("ann@example.com"));
  assert.match(issue.body, /the sender asked to be emailed about replies/);
  const stored = env.SENDERS.m.get("issue:7");
  assert.deepEqual(JSON.parse(stored.v), { email: "ann@example.com", name: "Ann", title: "[comment] Parcel", url: "https://github.com/owner/vocab/issues/7" });
  assert.equal(stored.opts.expirationTtl, 365 * 24 * 3600);
  // Without notifications configured, the address is ignored.
  const gh2 = fake();
  const r2 = await handle(post(form({ email: "ann@example.com" })), base, gh2.impl);
  assert.equal((await r2.json()).notify, false);
  assert.match(gh2.calls[0].body.body, /the sender is not notified/);
  // A malformed address is refused.
  assert.equal((await handle(post(form({ email: "not an address" })), env, fake().impl)).status, 400);
});

test("the notify workflow emails replies and the closing, then forgets the address", async () => {
  const env = notifyEnv();
  env.SENDERS.m.set("issue:7", { v: JSON.stringify({ email: "ann@example.com", name: "Ann", title: "[comment] Parcel", url: "https://github.com/owner/vocab/issues/7" }) });
  const gh = fake();
  const auth = { Authorization: "Bearer s3cret" };
  assert.equal((await handle(post({ issue: 7, event: "comment", text: "Thanks!" }, "/notify", {}), env, gh.impl)).status, 401);
  assert.equal((await handle(post({ issue: 8, event: "comment", text: "x" }, "/notify", auth), env, gh.impl)).status, 200); // nobody to tell
  let r = await handle(post({ issue: 7, event: "comment", text: "Thanks, we'll change it." }, "/notify", auth), env, gh.impl);
  assert.deepEqual(await r.json(), { ok: true, sent: true });
  const mail = gh.calls.find((c) => c.url.includes("resend")).body;
  assert.deepEqual(mail.to, ["ann@example.com"]);
  assert.equal(mail.subject, "A reply to your feedback: [comment] Parcel");
  assert.match(mail.text, /Hello Ann,\n\nSomeone answered your feedback about Acme:\n\nThanks, we'll change it\./);
  assert.match(mail.text, /Stop these emails: https:\/\/bot\.example\/unsubscribe\?issue=7&key=[0-9a-f]{32}/);
  r = await handle(post({ issue: 7, event: "closed", reason: "completed" }, "/notify", auth), env, gh.impl);
  assert.equal((await r.json()).sent, true);
  assert.match(gh.calls.filter((c) => c.url.includes("resend")).pop().body.subject, /^Your feedback was handled/);
  assert.equal(env.SENDERS.m.has("issue:7"), false);
});

test("the unsubscribe link deletes the address; a wrong key doesn't", async () => {
  const env = notifyEnv();
  env.SENDERS.m.set("issue:7", { v: "{}" });
  const get = (url) => handle(new Request(url), env, fake().impl);
  assert.match(await (await get("https://bot.example/unsubscribe?issue=7&key=00")).text(), /not valid/);
  assert.equal(env.SENDERS.m.has("issue:7"), true);
  assert.match(await (await get(await unsubscribeUrl("https://bot.example/x", 7, env))).text(), /deleted/);
  assert.equal(env.SENDERS.m.has("issue:7"), false);
});
