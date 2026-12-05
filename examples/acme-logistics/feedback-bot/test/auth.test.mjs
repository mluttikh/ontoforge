import { test } from "node:test";
import assert from "node:assert/strict";
import { handle } from "../worker.js";
import { webUrl } from "../auth.js";

const env = {
  GITHUB_REPO: "acme/vocab", BASE_IRI: "https://example.org/def/", ALLOWED_ORIGINS: "https://acme.github.io",
  GITHUB_CLIENT_ID: "Iv1.abc", GITHUB_CLIENT_SECRET: "s3cret",
};
const EDITOR = "https://acme.github.io/vocab/edit/";
const get = (path, e = env, f) => handle(new Request("https://bot.example" + path), e, f);

test("sign-in is advertised only when configured", async () => {
  assert.deepEqual(await (await get("/auth/config")).json(), { enabled: true });
  assert.deepEqual(await (await get("/auth/config", { ...env, GITHUB_CLIENT_SECRET: "" })).json(), { enabled: false });
});

test("login sends the visitor to GitHub with a signed state", async () => {
  const r = await get("/auth/login?return=" + encodeURIComponent(EDITOR));
  assert.equal(r.status, 302);
  const to = new URL(r.headers.get("Location"));
  assert.equal(to.origin + to.pathname, "https://github.com/login/oauth/authorize");
  assert.equal(to.searchParams.get("client_id"), "Iv1.abc");
  assert.equal(to.searchParams.get("redirect_uri"), "https://bot.example/auth/callback");
  assert.match(to.searchParams.get("state"), /^[\w-]+\.[\w-]+$/);
});

test("only the project's own website may start a sign-in", async () => {
  for (const back of ["https://evil.example/edit/", "javascript:alert(1)", ""]) {
    assert.equal((await get("/auth/login?return=" + encodeURIComponent(back))).status, 400);
  }
});

test("the callback exchanges the code and hands the token to the editor in the fragment", async () => {
  const login = await get("/auth/login?return=" + encodeURIComponent(EDITOR + "#term=truck"));
  const state = new URL(login.headers.get("Location")).searchParams.get("state");
  let sent;
  const exchange = async (url, init) => {
    sent = { url, body: JSON.parse(init.body) };
    return Response.json({ access_token: "ghu_token/+=" });
  };
  const r = await get(`/auth/callback?code=c0de&state=${encodeURIComponent(state)}`, env, exchange);
  assert.equal(r.status, 302);
  assert.equal(r.headers.get("Location"), EDITOR + "#token=" + encodeURIComponent("ghu_token/+="));
  assert.equal(sent.url, "https://github.com/login/oauth/access_token");
  assert.deepEqual([sent.body.client_id, sent.body.client_secret, sent.body.code], ["Iv1.abc", "s3cret", "c0de"]);
});

test("a forged or tampered state is refused", async () => {
  const login = await get("/auth/login?return=" + encodeURIComponent(EDITOR));
  const state = new URL(login.headers.get("Location")).searchParams.get("state");
  const [payload, sig] = state.split(".");
  const forged = Buffer.from(JSON.stringify({ r: "https://evil.example/", t: Date.now(), n: "x" })).toString("base64url");
  const never = async () => { throw new Error("must not exchange"); };
  for (const s of [`${forged}.${sig}`, `${payload}.AAAA`, "nonsense"]) {
    assert.equal((await get(`/auth/callback?code=c&state=${encodeURIComponent(s)}`, env, never)).status, 400);
  }
});

test("GitHub's web address follows the API address", () => {
  assert.equal(webUrl({}), "https://github.com");
  assert.equal(webUrl({ GITHUB_API_URL: "https://api.acme.ghe.com" }), "https://acme.ghe.com");
  assert.equal(webUrl({ GITHUB_API_URL: "https://github.acme.com/api/v3" }), "https://github.acme.com");
  assert.equal(webUrl({ GITHUB_WEB_URL: "https://git.acme.com/" }), "https://git.acme.com");
});
