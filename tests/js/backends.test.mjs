// The editor's GitHub backend against an in-memory GitHub (REST + the GraphQL commit mutation).
import { test } from "node:test";
import assert from "node:assert/strict";
import { GitHubBackend, ConflictError, blobSha } from "../../src/termloom/editor/backends.js";

function fakeGitHub({ login = "ann", push = true } = {}) {
  const gh = { refs: { main: "c0" }, commits: { c0: { "vocab/a.ttl": "A\n" } }, pulls: [], calls: [], n: 0 };
  const json = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });
  globalThis.fetch = async (url, init = {}) => {
    const u = new URL(url);
    const method = init.method || "GET";
    const path = u.pathname.replace("/api/v3", "");
    gh.calls.push(`${method} ${path}`);
    if (path === "/graphql") {
      const input = JSON.parse(init.body).variables.input;
      const branch = input.branch.branchName;
      if (gh.refs[branch] !== input.expectedHeadOid) return json({ errors: [{ message: "Expected branch to point to x" }] });
      const files = { ...gh.commits[gh.refs[branch]] };
      for (const a of input.fileChanges.additions) files[a.path] = Buffer.from(a.contents, "base64").toString("utf8");
      for (const d of input.fileChanges.deletions || []) delete files[d.path];
      const oid = "c" + ++gh.n;
      gh.commits[oid] = files;
      gh.refs[branch] = oid;
      gh.lastMessage = input.message.headline;
      return json({ data: { createCommitOnBranch: { commit: { oid } } } });
    }
    if (path === "/user") return json({ login });
    const rest = path.replace("/repos/acme/vocab", "");
    if (rest === "") return json({ default_branch: "main", permissions: { push } });
    if (rest === "/pulls" && method === "GET") {
      const state = u.searchParams.get("state");
      return json(gh.pulls.filter((p) => p.state === state && (!u.searchParams.get("head") || `acme:${p.head.ref}` === u.searchParams.get("head"))));
    }
    if (rest === "/pulls" && method === "POST") {
      const b = JSON.parse(init.body);
      const p = { number: 7, html_url: "https://github.example/pr/7", title: b.title, state: "open", user: { login }, head: { ref: b.head, repo: { full_name: "acme/vocab" } } };
      gh.pulls.push(p);
      return json(p, 201);
    }
    let m = rest.match(/^\/git\/matching-refs\/heads\/(.*)$/);
    if (m) return json(Object.keys(gh.refs).filter((r) => r.startsWith(decodeURIComponent(m[1]))).map((r) => ({ ref: "refs/heads/" + r })));
    m = rest.match(/^\/git\/ref\/heads\/(.*)$/);
    if (m) return gh.refs[decodeURIComponent(m[1])] ? json({ object: { sha: gh.refs[decodeURIComponent(m[1])] } }) : json({}, 404);
    if (rest === "/git/refs" && method === "POST") {
      const b = JSON.parse(init.body);
      gh.refs[b.ref.replace("refs/heads/", "")] = b.sha;
      return json({}, 201);
    }
    m = rest.match(/^\/contents\/(.*)$/);
    if (m) {
      const ref = u.searchParams.get("ref");
      const files = gh.commits[gh.refs[ref] || ref];
      const text = files && files[decodeURIComponent(m[1])];
      if (text === undefined) return json({ message: "Not Found" }, 404);
      return json({ content: Buffer.from(text).toString("base64"), sha: await blobSha(text) });
    }
    m = rest.match(/^\/compare\/(.*)\.\.\.(.*)$/);
    if (m) {
      const a = gh.commits[gh.refs[decodeURIComponent(m[1])]], b = gh.commits[gh.refs[decodeURIComponent(m[2])]];
      return json({ files: [...new Set([...Object.keys(a), ...Object.keys(b)])].sort().filter((f) => a[f] !== b[f])
        .map((f) => ({ filename: f, status: !(f in b) ? "removed" : f in a ? "modified" : "added" })) });
    }
    return json({ message: `unexpected ${method} ${path}` }, 500);
  };
  return gh;
}

const settings = (apiUrl = "https://api.github.com") => ({ github: { repo: "acme/vocab", branch: "main", path: "", apiUrl } });

test("the first save creates a personal branch; saves are commits on it; main is untouched", async () => {
  const gh = fakeGitHub();
  const b = new GitHubBackend(settings(), "t");
  assert.deepEqual(await b.start(), { user: "ann", canWrite: true, note: "" });
  assert.equal(b.branch, "");
  const a = await b.read("vocab/a.ttl");
  await b.write("vocab/a.ttl", "A2\n", a.sha, 'Change "A"');
  assert.match(b.branch, /^edit\/ann-\d{12}$/);
  assert.equal(gh.commits[gh.refs[b.branch]]["vocab/a.ttl"], "A2\n");
  assert.equal(gh.commits[gh.refs.main]["vocab/a.ttl"], "A\n");
  await b.write("vocab/b.ttl", "B\n", null, 'Add term "B"');
  assert.deepEqual(await b.changes(), [{ path: "vocab/a.ttl", status: "modified" }, { path: "vocab/b.ttl", status: "added" }]);
  assert.deepEqual(await b.overlay(), { "vocab/a.ttl": "A2\n", "vocab/b.ttl": "B\n" });
});

test("a save based on an old version is refused", async () => {
  const gh = fakeGitHub();
  const b = new GitHubBackend(settings(), "t");
  await b.start();
  const a = await b.read("vocab/a.ttl");
  await b.write("vocab/a.ttl", "A2\n", a.sha, "first");
  await assert.rejects(b.write("vocab/a.ttl", "A3\n", a.sha, "stale"), ConflictError);
  await assert.rejects(b.write("vocab/a.ttl", "A3\n", null, "creating an existing file"), ConflictError);
  assert.equal(gh.commits[gh.refs[b.branch]]["vocab/a.ttl"], "A2\n");
});

test("submitting opens a pull request, and the next session continues on its branch", async () => {
  const gh = fakeGitHub();
  const b = new GitHubBackend(settings(), "t");
  await b.start();
  await b.write("vocab/a.ttl", "A2\n", (await b.read("vocab/a.ttl")).sha, "x");
  const pr = await b.submit("Changes", "body");
  assert.equal(pr.number, 7);
  const again = new GitHubBackend(settings(), "t");
  await again.start();
  assert.equal(again.branch, b.branch);
  assert.equal(again.pull.number, 7);
  assert.equal((await again.read("vocab/a.ttl")).text, "A2\n");
  gh.pulls[0].state = "closed"; // after merging, a new session starts afresh
  const later = new GitHubBackend(settings(), "t");
  await later.start();
  assert.equal(later.branch, "");
});

test("read-only people are told so; Enterprise Server uses its own GraphQL address", async () => {
  fakeGitHub({ push: false });
  const b = new GitHubBackend(settings("https://git.acme.com/api/v3"), "t");
  const info = await b.start();
  assert.equal(info.canWrite, false);
  assert.match(info.note, /write access/);
  assert.equal(b.graphqlUrl(), "https://git.acme.com/api/graphql");
  assert.equal(new GitHubBackend(settings("https://api.acme.ghe.com"), "t").graphqlUrl(), "https://api.acme.ghe.com/graphql");
});

test("a move is one commit that deletes one file and adds another; original() reads the official version", async () => {
  const gh = fakeGitHub();
  const b = new GitHubBackend(settings(), "t");
  await b.start();
  const a = await b.read("vocab/a.ttl");
  await b.commit([{ path: "vocab/a.ttl", text: null, sha: a.sha }, { path: "vocab/x/a.ttl", text: "A\n", sha: null }], "Move");
  const files = gh.commits[gh.refs[b.branch]];
  assert.deepEqual(Object.keys(files), ["vocab/x/a.ttl"]);
  assert.equal(gh.lastMessage, "Move");
  assert.deepEqual(await b.changes(), [{ path: "vocab/a.ttl", status: "removed" }, { path: "vocab/x/a.ttl", status: "added" }]);
  assert.deepEqual(await b.original("vocab/a.ttl"), { text: "A\n" });
  assert.equal(await b.original("vocab/x/a.ttl"), null);
  // Nothing is committed when one of the files changed in the meantime.
  await assert.rejects(b.commit([{ path: "vocab/x/a.ttl", text: null, sha: "stale" }, { path: "vocab/b.ttl", text: "B\n", sha: null }], "x"), ConflictError);
  assert.equal(gh.refs[b.branch], Object.keys(gh.commits).at(-1));
  assert.ok(!("vocab/b.ttl" in gh.commits[gh.refs[b.branch]]));
});
