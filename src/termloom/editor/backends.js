// Where the editor reads and writes files. Both backends offer the same calls:
//   start()                 -> { user, canWrite, note }
//   read(path)              -> { text, sha } or null if the file doesn't exist
//   write(path, text, sha, message) -> { sha, issues? }   (sha null: create; a stale sha is refused)
//   changes()               -> [{ path, status }]           files changed in this editing session
//   overlay()               -> { path: text | null }       current versions of the changed files
// GitHub only: submit(title, body), review() -> pull request info.

export class ConflictError extends Error {}

async function check(r, what) {
  if (r.ok) return r;
  let message = "";
  try { message = (await r.json()).message || ""; } catch (e) { /* not JSON */ }
  const err = new Error(`${what} failed: ${r.status} ${message}`.trim());
  err.status = r.status;
  throw err;
}

// -- local files, through `termloom edit` -------------------------------------------------------

export class LocalBackend {
  constructor(settings) {
    this.s = settings;
    this.kind = "local";
  }

  async call(method, path, body) {
    const r = await fetch("api/" + path, {
      method,
      headers: { "Content-Type": "application/json", "X-Termloom": "1" },
      body: body ? JSON.stringify(body) : undefined,
    });
    if (r.status === 409) throw new ConflictError((await r.json()).message);
    return (await check(r, `${method} ${path}`)).json();
  }

  async start() {
    return { user: "", canWrite: true, note: "Changes are saved to the files in your project folder." };
  }

  async read(path) {
    const r = await this.call("GET", "file?path=" + encodeURIComponent(path));
    return r.exists ? { text: r.text, sha: r.sha } : null;
  }

  async write(path, text, sha, message) {
    return this.call("PUT", "file", { path, text, sha, message });
  }

  async changes() {
    return (await this.call("GET", "changes")).files;
  }

  async overlay() {
    return {}; // the snapshot is read live from disk
  }
}

// -- GitHub: a personal branch per editing session, a pull request to submit -------------------------

const enc = new TextEncoder();
const dec = new TextDecoder();

function toBase64(text) {
  const bytes = enc.encode(text);
  let s = "";
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}
function fromBase64(b64) {
  return dec.decode(Uint8Array.from(atob(b64.replace(/\s/g, "")), (c) => c.charCodeAt(0)));
}

export const BRANCH_PREFIX = "edit/";

export class GitHubBackend {
  constructor(settings, token) {
    this.s = settings;
    this.gh = settings.github;
    this.token = token;
    this.kind = "github";
    this.branch = "";
    this.pull = null;
  }

  repoPath(path) {
    return (this.gh.path ? this.gh.path.replace(/\/+$/, "") + "/" : "") + path;
  }

  fromRepoPath(p) {
    const prefix = this.gh.path ? this.gh.path.replace(/\/+$/, "") + "/" : "";
    return p.startsWith(prefix) ? p.slice(prefix.length) : null;
  }

  async api(method, path, body, ok = []) {
    const url = path.startsWith("/") ? this.gh.apiUrl + path : `${this.gh.apiUrl}/repos/${this.gh.repo}/${path}`;
    const r = await fetch(url, {
      method,
      headers: {
        Authorization: `Bearer ${this.token}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        ...(body ? { "Content-Type": "application/json" } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
      cache: "no-store",
    });
    if (ok.includes(r.status)) return { status: r.status };
    await check(r, `${method} ${path.split("?")[0]}`);
    return r.status === 204 ? {} : r.json();
  }

  async start() {
    const me = await this.api("GET", "/user");
    this.login = me.login;
    const repo = await this.api("GET", "");
    this.base = this.gh.branch || repo.default_branch;
    const canWrite = !!(repo.permissions && repo.permissions.push);
    // Continue the editing session of an open pull request of mine, if there is one.
    const owner = this.gh.repo.split("/")[0];
    const pulls = await this.api("GET", `pulls?state=open&base=${encodeURIComponent(this.base)}&per_page=100`);
    const mine = pulls.find((p) => p.user && p.user.login === this.login && p.head.ref.startsWith(BRANCH_PREFIX) &&
      p.head.repo && p.head.repo.full_name === this.gh.repo);
    if (mine) {
      this.branch = mine.head.ref;
      this.pull = { number: mine.number, url: mine.html_url, title: mine.title };
    } else {
      // An unsubmitted branch from earlier (not yet merged, no pull request).
      const refs = await this.api("GET", `git/matching-refs/heads/${BRANCH_PREFIX}${encodeURIComponent(this.login)}-`);
      const candidates = refs.map((r) => r.ref.replace("refs/heads/", "")).sort().reverse();
      for (const b of candidates) {
        const closed = await this.api("GET", `pulls?state=closed&head=${encodeURIComponent(owner + ":" + b)}`);
        if (!closed.length) { this.branch = b; break; }
      }
    }
    return {
      user: this.login,
      canWrite,
      note: canWrite ? "" : "You can't change this repository. Ask the vocabulary's maintainers for write access.",
    };
  }

  ref() {
    return this.branch || this.base;
  }

  async read(path) {
    const r = await fetch(`${this.gh.apiUrl}/repos/${this.gh.repo}/contents/${encodeURI(this.repoPath(path))}?ref=${encodeURIComponent(this.ref())}`, {
      headers: { Authorization: `Bearer ${this.token}`, Accept: "application/vnd.github+json" },
      cache: "no-store",
    });
    if (r.status === 404) return null;
    const data = await (await check(r, "Reading " + path)).json();
    return { text: fromBase64(data.content), sha: data.sha };
  }

  async ensureBranch() {
    if (this.branch) return;
    const stamp = new Date().toISOString().slice(0, 16).replace(/[-:T]/g, "");
    const name = `${BRANCH_PREFIX}${this.login}-${stamp}`;
    const head = await this.api("GET", `git/ref/heads/${encodeURIComponent(this.base)}`);
    await this.api("POST", "git/refs", { ref: `refs/heads/${name}`, sha: head.object.sha });
    this.branch = name;
  }

  async write(path, text, sha, message) {
    await this.ensureBranch();
    const body = { message, content: toBase64(text), branch: this.branch, ...(sha ? { sha } : {}) };
    try {
      const r = await this.api("PUT", `contents/${encodeURI(this.repoPath(path))}`, body);
      return { sha: r.content.sha };
    } catch (e) {
      if (e.status === 409 || e.status === 422) {
        throw new ConflictError("Someone else changed this term in the meantime. It has been reloaded; please make your change again.");
      }
      throw e;
    }
  }

  async compare() {
    if (!this.branch) return [];
    const c = await this.api("GET", `compare/${encodeURIComponent(this.base)}...${encodeURIComponent(this.branch)}`);
    return (c.files || []).map((f) => ({ path: this.fromRepoPath(f.filename), status: f.status })).filter((f) => f.path);
  }

  async changes() {
    return (await this.compare()).filter((f) => f.path.endsWith(".ttl"));
  }

  async overlay() {
    const out = {};
    for (const f of await this.changes()) {
      const file = f.status === "removed" ? null : await this.read(f.path);
      out[f.path] = file ? file.text : null;
    }
    return out;
  }

  async submit(title, body) {
    if (this.pull) return this.pull;
    const p = await this.api("POST", "pulls", { title, body, head: this.branch, base: this.base });
    this.pull = { number: p.number, url: p.html_url, title: p.title };
    return this.pull;
  }
}
