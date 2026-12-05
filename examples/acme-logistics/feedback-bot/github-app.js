// Log in to GitHub as a GitHub App (recommended for companies) instead of with a personal token.
// GitHub's app private keys are PKCS#1 PEM ("BEGIN RSA PRIVATE KEY"); Web Crypto only reads PKCS#8,
// so the key is wrapped first. Tokens are scoped to one repository with only "issues: write" and
// cached until shortly before they expire (they live an hour).

const enc = new TextEncoder();

function b64url(bytes) {
  let s = "";
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function pemBytes(pem) {
  const body = pem.replace(/-----[^-]+-----/g, "").replace(/\\n/g, "").replace(/\s+/g, "");
  return Uint8Array.from(atob(body), (c) => c.charCodeAt(0));
}

function derLength(n) {
  if (n < 0x80) return [n];
  const out = [];
  while (n > 0) { out.unshift(n & 0xff); n >>= 8; }
  return [0x80 | out.length, ...out];
}

function der(tag, content) {
  return Uint8Array.from([tag, ...derLength(content.length), ...content]);
}

/** Wrap a PKCS#1 RSA key in a PKCS#8 structure. */
function pkcs1ToPkcs8(pkcs1) {
  const version = Uint8Array.from([0x02, 0x01, 0x00]);
  const algorithm = Uint8Array.from([0x30, 0x0d, 0x06, 0x09, 0x2a, 0x86, 0x48, 0x86, 0xf7, 0x0d, 0x01, 0x01, 0x01, 0x05, 0x00]);
  return der(0x30, [...version, ...algorithm, ...der(0x04, pkcs1)]);
}

async function importKey(pem) {
  const bytes = pemBytes(pem);
  const pkcs8 = /BEGIN RSA PRIVATE KEY/.test(pem) ? pkcs1ToPkcs8(bytes) : bytes;
  return crypto.subtle.importKey("pkcs8", pkcs8, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["sign"]);
}

export async function appJwt(appId, pem, now = Math.floor(Date.now() / 1000)) {
  const header = b64url(enc.encode(JSON.stringify({ alg: "RS256", typ: "JWT" })));
  // Backdated a minute against clock drift; GitHub accepts at most ten minutes.
  const payload = b64url(enc.encode(JSON.stringify({ iat: now - 60, exp: now + 540, iss: String(appId) })));
  const key = await importKey(pem);
  const signature = await crypto.subtle.sign("RSASSA-PKCS1-v1_5", key, enc.encode(`${header}.${payload}`));
  return `${header}.${payload}.${b64url(new Uint8Array(signature))}`;
}

const cache = new Map(); // repo -> { token, expires }

export function clearTokenCache() {
  cache.clear();
}

async function call(fetchImpl, url, method, auth, body) {
  const r = await fetchImpl(url, {
    method,
    headers: {
      Authorization: `Bearer ${auth}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "termloom-feedback-bot",
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) throw new Error(`GitHub App login failed at ${new URL(url).pathname}: ${r.status} ${(await r.text()).slice(0, 200)}`);
  return r.json();
}

/** A token for env.GITHUB_REPO: the app's installation token, or the personal token GITHUB_TOKEN. */
export async function githubToken(env, api, fetchImpl) {
  if (!env.GITHUB_APP_ID) return env.GITHUB_TOKEN;
  const repo = env.GITHUB_REPO;
  const cached = cache.get(repo);
  if (cached && cached.expires - Date.now() > 5 * 60 * 1000) return cached.token;
  const jwt = await appJwt(env.GITHUB_APP_ID, env.GITHUB_APP_PRIVATE_KEY);
  const installation = env.GITHUB_APP_INSTALLATION_ID ||
    (await call(fetchImpl, `${api}/repos/${repo}/installation`, "GET", jwt)).id;
  const result = await call(fetchImpl, `${api}/app/installations/${installation}/access_tokens`, "POST", jwt, {
    repositories: [repo.split("/")[1]],
    permissions: { issues: "write" },
  });
  cache.set(repo, { token: result.token, expires: Date.parse(result.expires_at) });
  return result.token;
}
