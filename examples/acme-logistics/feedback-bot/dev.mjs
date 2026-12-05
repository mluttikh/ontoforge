// Run the feedback bot locally under Node, for trying the website form without deploying:
//   node dev.mjs                      # dry run: shows the issue it would create
//   GITHUB_TOKEN=... node dev.mjs     # really creates issues in GITHUB_REPO
//   GITHUB_APP_ID=... GITHUB_APP_PRIVATE_KEY_FILE=app.pem node dev.mjs   # the same, as a GitHub App
// Settings come from wrangler.toml [vars], overridable with environment variables.
import { createServer } from "node:http";
import { readFileSync } from "node:fs";
import { handle } from "./worker.js";

const vars = {};
const toml = readFileSync(new URL("./wrangler.toml", import.meta.url), "utf8");
const section = toml.split(/^\[vars\]\s*$/m)[1]?.split(/^\[/m)[0] || "";
for (const m of section.matchAll(/^([A-Z_]+)\s*=\s*"([^"]*)"/gm)) vars[m[1]] = m[2];
const SECRETS = ["GITHUB_TOKEN", "GITHUB_APP_ID", "GITHUB_APP_PRIVATE_KEY", "GITHUB_APP_INSTALLATION_ID", "GITHUB_CLIENT_ID", "GITHUB_CLIENT_SECRET", "GITHUB_WEB_URL", "TURNSTILE_SECRET", "DRY_RUN"];
const env = { ...vars, ...Object.fromEntries(Object.entries(process.env).filter(([k]) => k in vars || SECRETS.includes(k))) };
if (process.env.GITHUB_APP_PRIVATE_KEY_FILE) env.GITHUB_APP_PRIVATE_KEY = readFileSync(process.env.GITHUB_APP_PRIVATE_KEY_FILE, "utf8");
if (!env.GITHUB_TOKEN && !env.GITHUB_APP_ID && env.DRY_RUN === undefined) env.DRY_RUN = "true";
// Local websites (termloom serve, or a file opened from disk) may always send feedback here.
env.ALLOWED_ORIGINS = [env.ALLOWED_ORIGINS, "http://localhost:8000", "http://127.0.0.1:8000", "null"].filter(Boolean).join(",");

const port = Number(process.env.PORT || 8787);
createServer(async (req, res) => {
  const chunks = [];
  for await (const c of req) chunks.push(c);
  const body = req.method === "POST" ? Buffer.concat(chunks) : undefined;
  const request = new Request(`http://localhost:${port}${req.url}`, { method: req.method, headers: req.headers, body });
  const response = await handle(request, env);
  res.writeHead(response.status, Object.fromEntries(response.headers));
  const text = await response.text();
  res.end(text);
  console.log(`${req.method} ${response.status} ${text.slice(0, 300)}`);
}).listen(port, () => {
  console.log(`Feedback bot on http://localhost:${port} for ${env.GITHUB_REPO}${env.DRY_RUN === "true" ? " (dry run: no issues are created)" : ""}`);
});
