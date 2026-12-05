// "Sign in with GitHub" for the editor on the website (optional). The editor is a static page, and
// GitHub's sign-in needs a client secret to exchange the one-time code for a token, so the bot does
// that one step. Uses a GitHub App's user authorisation: the token can do no more than both the app
// and the person may, and it expires after eight hours.
//
//   GITHUB_CLIENT_ID      the GitHub App's client ID (Settings of the app, "Client ID")
//   GITHUB_CLIENT_SECRET  secret: a client secret generated for the app
//   GITHUB_WEB_URL        optional: GitHub's web address; derived from GITHUB_API_URL
//
// Routes: GET /auth/config, GET /auth/login?return=<editor URL>, GET /auth/callback (GitHub returns here).
// The token is handed to the editor in the URL fragment (#token=...), which browsers never send to servers.

const enc = new TextEncoder();
const MAX_AGE = 10 * 60 * 1000;

export function webUrl(env) {
  if (env.GITHUB_WEB_URL) return String(env.GITHUB_WEB_URL).replace(/\/+$/, "");
  const api = new URL(String(env.GITHUB_API_URL || "https://api.github.com"));
  if (api.hostname === "api.github.com") return "https://github.com";
  if (api.hostname.startsWith("api.") && api.hostname.endsWith(".ghe.com")) return `https://${api.hostname.slice(4)}`;
  return api.origin; // Enterprise Server: https://host/api/v3 -> https://host
}

function b64url(bytes) {
  let s = "";
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

async function hmac(secret, text) {
  const key = await crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return b64url(new Uint8Array(await crypto.subtle.sign("HMAC", key, enc.encode(text))));
}

function page(status, title, text, link) {
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const body = `<!DOCTYPE html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>${esc(title)}</title><body style="font-family:system-ui;max-width:560px;margin:60px auto;padding:0 20px">
<h1>${esc(title)}</h1><p>${esc(text)}</p>${link ? `<p><a href="${esc(link)}">Back to the editor</a></p>` : ""}`;
  return new Response(body, { status, headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" } });
}

function allowedReturn(returnUrl, env) {
  try {
    const u = new URL(returnUrl);
    const allowed = String(env.ALLOWED_ORIGINS || "").split(",").map((o) => o.trim()).filter(Boolean);
    return (u.protocol === "https:" || u.hostname === "localhost" || u.hostname === "127.0.0.1") && allowed.includes(u.origin);
  } catch (e) {
    return false;
  }
}

export function authEnabled(env) {
  return !!(env.GITHUB_CLIENT_ID && env.GITHUB_CLIENT_SECRET);
}

export async function handleAuth(request, env, fetchImpl, corsHeaders) {
  const url = new URL(request.url);
  if (url.pathname === "/auth/config") {
    return new Response(JSON.stringify({ enabled: authEnabled(env) }), {
      headers: { ...corsHeaders, "Content-Type": "application/json", "Cache-Control": "no-store" },
    });
  }
  if (!authEnabled(env)) return page(404, "Sign-in is not set up", "This feedback bot has no GitHub sign-in configured.");
  const self = `${url.origin}/auth/callback`;

  if (url.pathname === "/auth/login") {
    const back = url.searchParams.get("return") || "";
    if (!allowedReturn(back, env)) return page(400, "Can't sign in from here", "This page may not use this sign-in. Check ALLOWED_ORIGINS.");
    const payload = b64url(enc.encode(JSON.stringify({ r: back, t: Date.now(), n: b64url(crypto.getRandomValues(new Uint8Array(12))) })));
    const state = `${payload}.${await hmac(env.GITHUB_CLIENT_SECRET, payload)}`;
    const target = new URL(`${webUrl(env)}/login/oauth/authorize`);
    target.searchParams.set("client_id", env.GITHUB_CLIENT_ID);
    target.searchParams.set("redirect_uri", self);
    target.searchParams.set("state", state);
    return Response.redirect(target.toString(), 302);
  }

  if (url.pathname === "/auth/callback") {
    const [payload, sig] = String(url.searchParams.get("state") || "").split(".");
    let back = "";
    try {
      if (!payload || sig !== (await hmac(env.GITHUB_CLIENT_SECRET, payload))) throw new Error("bad state");
      const data = JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(payload.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0))));
      if (Date.now() - data.t > MAX_AGE || !allowedReturn(data.r, env)) throw new Error("expired");
      back = data.r;
    } catch (e) {
      return page(400, "Sign-in failed", "The sign-in took too long or was not started from the editor. Please try again.");
    }
    const code = url.searchParams.get("code");
    if (!code) return page(400, "Sign-in cancelled", "You did not allow the editor to use your GitHub account.", back);
    const r = await fetchImpl(`${webUrl(env)}/login/oauth/access_token`, {
      method: "POST",
      headers: { Accept: "application/json", "Content-Type": "application/json", "User-Agent": "termloom-feedback-bot" },
      body: JSON.stringify({ client_id: env.GITHUB_CLIENT_ID, client_secret: env.GITHUB_CLIENT_SECRET, code, redirect_uri: self }),
    });
    const result = await r.json().catch(() => ({}));
    if (!r.ok || !result.access_token) {
      console.log(`Token exchange failed: ${r.status} ${result.error || ""}`);
      return page(502, "Sign-in failed", "GitHub did not accept the sign-in. Please try again.", back);
    }
    return Response.redirect(`${back.split("#")[0]}#token=${encodeURIComponent(result.access_token)}`, 302);
  }
  return page(404, "Not found", "");
}
