// Production token service for the Nuance page, run by systemd behind nginx.
// nginx serves the built page (dist/), checks the site password and adds HTTPS;
// it forwards only POST /api/nuance-token here. This process listens on
// 127.0.0.1 only and reads its settings from the environment (systemd's
// EnvironmentFile):
//   NUANCELABS_API_KEY     the nk_ key (required)
//   NUANCE_PUBLIC_ORIGIN   the page's origin, e.g. https://avatar-1.chateval.org (required)
//   NUANCE_PORT            default 8002
//   NUANCE_END_USER_ID, NUANCE_API_URL, NUANCE_TIMEOUT_MS   as for the dev server
// Plain Node 18.2+, no dependencies: `node server.js`.
import { realpathSync } from "node:fs";
import { createServer } from "node:http";
import { fileURLToPath } from "node:url";
import { END_USER_ID_RE, apiUrlFrom, hasUsableKey, mintToken, timeoutMsFrom } from "./token-service.js";

const CONFIG_PATH = fileURLToPath(new URL("../agent_config.json", import.meta.url));

/** The service's request handler; exported for tests. */
export function createTokenServer(env) {
  return createServer(async (req, res) => {
    const send = (status, body) => {
      res.writeHead(status, { "Content-Type": "application/json", "Cache-Control": "no-store" });
      res.end(JSON.stringify(body));
    };
    // Everything inside the try: an error must become an error response, never an
    // unhandled rejection that would stop the process.
    try {
      // Compare the raw path (no URL parsing, which can throw on odd targets).
      if (req.url.split("?", 1)[0] !== "/api/nuance-token") return send(404, { error: "Not found." });
      if (req.method !== "POST") return send(405, { error: "Use POST." });
      // Access control is nginx's site password; this service trusts anything that
      // reaches 127.0.0.1:8002, i.e. any process on this machine. The Origin check
      // is only a CSRF guard: browsers send Origin on every POST, so another
      // site's page in a signed-in browser is refused.
      if (!env.NUANCE_PUBLIC_ORIGIN || req.headers.origin !== env.NUANCE_PUBLIC_ORIGIN) {
        return send(403, { error: "Cross-origin requests are refused." });
      }
      const result = await mintToken(env, CONFIG_PATH);
      for (const warning of result.warnings) console.warn(`[nuance] ${warning}`);
      send(200, result);
    } catch (error) {
      console.error(`[nuance] ${error.message}`);
      // mintToken's own errors carry 4xx/5xx statuses; anything else is a 500.
      const status = Number.isInteger(error.status) && error.status >= 400 && error.status <= 599 ? error.status : 500;
      if (!res.headersSent) send(status, { error: String(error.message) });
    }
  });
}

// Started as `node server.js` (not imported by a test)? Node resolves symlinks
// for import.meta.url but not for argv[1], so compare the real paths.
function startedDirectly() {
  try {
    return Boolean(process.argv[1]) && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url);
  } catch {
    return false; // argv[1] isn't a file, so this module was imported
  }
}

if (startedDirectly()) {
  const env = process.env;
  // Refuse to start with a missing or malformed setting, so systemd shows the failure.
  const problems = [];
  const wholeNumberIn = (value, min, max) => /^\d+$/.test(value) && Number(value) >= min && Number(value) <= max;
  // The origin must be written exactly as a browser sends it: https, a lowercase
  // host, no default ":443", no path. URL's own serialisation is that form.
  const isBrowserOrigin = (value) => {
    try {
      const url = new URL(value);
      return url.protocol === "https:" && url.port !== "0" && url.origin === value;
    } catch {
      return false;
    }
  };
  if (!isBrowserOrigin(env.NUANCE_PUBLIC_ORIGIN ?? "")) {
    problems.push("Set NUANCE_PUBLIC_ORIGIN to the page's https origin, e.g. https://avatar-1.chateval.org");
  }
  // A fixed port: nginx forwards to 127.0.0.1:8002, so 0 (a random port) would strand it.
  if (env.NUANCE_PORT && !wholeNumberIn(env.NUANCE_PORT, 1, 65535)) {
    problems.push("Set NUANCE_PORT to a fixed port number from 1 to 65535 (default 8002).");
  }
  if (timeoutMsFrom(env.NUANCE_TIMEOUT_MS) === null) {
    problems.push("Set NUANCE_TIMEOUT_MS to a whole number of milliseconds from 1 to 300000, or leave it out.");
  }
  // The key travels to this URL (mintToken checks this again on every request).
  if (apiUrlFrom(env.NUANCE_API_URL) === null) {
    problems.push("Set NUANCE_API_URL to https://api.nuancelabs.ai/… (http only for a stand-in on this machine), or leave it out.");
  }
  if (!hasUsableKey(env)) {
    problems.push("Set NUANCELABS_API_KEY to the nk_ key.");
  }
  if (!END_USER_ID_RE.test(env.NUANCE_END_USER_ID ?? "")) {
    problems.push("Set NUANCE_END_USER_ID: one fixed id for this deployment (letters, digits, _ . : - only; never an email or a name).");
  }
  if (problems.length) {
    for (const problem of problems) console.error(problem);
    process.exit(1);
  }
  const server = createTokenServer(env);
  server.listen(Number(env.NUANCE_PORT || 8002), "127.0.0.1", () => {
    console.log(`Nuance token service on http://127.0.0.1:${server.address().port} for ${env.NUANCE_PUBLIC_ORIGIN}`);
  });
}
