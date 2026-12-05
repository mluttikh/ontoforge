import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { generateKeyPairSync, createVerify } from "node:crypto";
import { handle } from "../worker.js";
import { appJwt, clearTokenCache } from "../github-app.js";

const { privateKey, publicKey } = generateKeyPairSync("rsa", { modulusLength: 2048 });
const PKCS1 = privateKey.export({ type: "pkcs1", format: "pem" }); // the format GitHub hands out
const PKCS8 = privateKey.export({ type: "pkcs8", format: "pem" });

const env = {
  GITHUB_REPO: "acme/vocab",
  GITHUB_API_URL: "https://github.example.com/api/v3",
  BASE_IRI: "https://example.org/def/",
  ALLOWED_ORIGINS: "https://acme.example",
  GITHUB_APP_ID: "12345",
  GITHUB_APP_PRIVATE_KEY: PKCS1,
};

function verifyJwt(jwt) {
  const [h, p, s] = jwt.split(".");
  const v = createVerify("RSA-SHA256");
  v.update(`${h}.${p}`);
  assert.ok(v.verify(publicKey, Buffer.from(s, "base64url")), "JWT signature");
  return JSON.parse(Buffer.from(p, "base64url").toString());
}

function fakeGitHub() {
  const calls = [];
  const impl = async (url, init) => {
    const path = new URL(url).pathname.replace("/api/v3", "");
    const auth = init.headers.Authorization.slice("Bearer ".length);
    calls.push({ path, method: init.method, auth, body: init.body ? JSON.parse(init.body) : null });
    if (path === "/repos/acme/vocab/installation") {
      assert.equal(verifyJwt(auth).iss, "12345");
      return Response.json({ id: 777 });
    }
    if (path === "/app/installations/777/access_tokens") {
      verifyJwt(auth);
      return Response.json({ token: "ghs_installation", expires_at: new Date(Date.now() + 3600_000).toISOString() }, { status: 201 });
    }
    if (path === "/repos/acme/vocab/issues") {
      assert.equal(auth, "ghs_installation");
      return Response.json({ html_url: "https://github.example.com/acme/vocab/issues/1", number: 1 }, { status: 201 });
    }
    return new Response("not found", { status: 404 });
  };
  return { calls, impl };
}

function post() {
  return new Request("https://bot.example/", {
    method: "POST",
    headers: { Origin: "https://acme.example" },
    body: JSON.stringify({
      kind: "comment", term: "https://example.org/def/truck", label: "Truck", started: Date.now() - 10_000,
      fields: { verdict: "It is wrong", comment: "Too vague." },
    }),
  });
}

beforeEach(() => clearTokenCache());

test("logs in as the GitHub App with a token for one repository and issues only", async () => {
  const gh = fakeGitHub();
  const r = await handle(post(), env, gh.impl);
  assert.equal(r.status, 201);
  assert.deepEqual(gh.calls.map((c) => c.path), ["/repos/acme/vocab/installation", "/app/installations/777/access_tokens", "/repos/acme/vocab/issues"]);
  assert.deepEqual(gh.calls[1].body, { repositories: ["vocab"], permissions: { issues: "write" } });
});

test("reuses the installation token until it nearly expires", async () => {
  const gh = fakeGitHub();
  await handle(post(), env, gh.impl);
  await handle(post(), env, gh.impl);
  assert.equal(gh.calls.filter((c) => c.path.endsWith("/access_tokens")).length, 1);
});

test("uses a configured installation ID and accepts PKCS#8 keys", async () => {
  const gh = fakeGitHub();
  const r = await handle(post(), { ...env, GITHUB_APP_INSTALLATION_ID: "777", GITHUB_APP_PRIVATE_KEY: PKCS8 }, gh.impl);
  assert.equal(r.status, 201);
  assert.ok(!gh.calls.some((c) => c.path.endsWith("/installation")));
});

test("keys pasted with literal \\n still work", async () => {
  const gh = fakeGitHub();
  const r = await handle(post(), { ...env, GITHUB_APP_PRIVATE_KEY: PKCS1.replace(/\n/g, "\\n") }, gh.impl);
  assert.equal(r.status, 201);
});

test("the JWT is short-lived and backdated against clock drift", async () => {
  const claims = verifyJwt(await appJwt("9", PKCS1, 1_000_000));
  assert.deepEqual(claims, { iat: 999_940, exp: 1_000_540, iss: "9" });
});

test("a failed login is reported to the visitor without details", async () => {
  const failing = async () => new Response("Bad credentials for key ...", { status: 401 });
  const r = await handle(post(), env, failing);
  assert.equal(r.status, 502);
  assert.ok(!(await r.text()).includes("credentials"));
});
