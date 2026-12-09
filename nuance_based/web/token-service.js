// Mints a Nuance session token (st_…) from agent_config.json and the nk_ key.
// Shared by the local dev server (vite.config.js) and the production server
// (server.js); each passes in the environment it read. Plain Node 18+, no deps.
import { readFile } from "node:fs/promises";

const DEFAULT_API_URL = "https://api.nuancelabs.ai/session-tokens";
const NUANCE_API_HOST = new URL(DEFAULT_API_URL).hostname;
export const END_USER_ID_RE = /^[A-Za-z0-9_.:\-]{1,128}$/;

/**
 * NUANCE_TIMEOUT_MS in milliseconds: 30 s when unset, else a plain whole number
 * from 1 to 300000. Returns null for anything else ("1e3", " 5000 ", "5000.0").
 * Shared with server.js's startup check so the two can't disagree.
 */
export function timeoutMsFrom(value) {
  if (value === undefined || value === "") return 30_000;
  return /^\d+$/.test(value) && Number(value) >= 1 && Number(value) <= 300_000 ? Number(value) : null;
}

/** Whether NUANCELABS_API_KEY holds a key, not nothing or the .env.example placeholder. */
export function hasUsableKey(env) {
  return Boolean(env.NUANCELABS_API_KEY) && env.NUANCELABS_API_KEY !== "your-nuancelabs-api-key";
}

/**
 * The URL the key is sent to: the default when NUANCE_API_URL is unset, else
 * that URL only if it is https to Nuance's own API host, or plain http to this
 * machine (a test stand-in). Returns null for anything else, so the key goes
 * nowhere else and never in cleartext. The value is returned as given: fetch
 * parses it with the same WHATWG parser, so it reaches the host judged here.
 */
export function apiUrlFrom(value) {
  if (value === undefined || value === "") return DEFAULT_API_URL;
  try {
    const url = new URL(value);
    if (url.username || url.password) return null; // error messages quote the URL
    const nuance = url.protocol === "https:" && url.hostname === NUANCE_API_HOST;
    const local = url.protocol === "http:" && ["127.0.0.1", "localhost", "[::1]"].includes(url.hostname);
    return nuance || local ? value : null;
  } catch {
    return null;
  }
}

export class HttpError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

/** Returns { token, warnings }, or throws an HttpError whose message is safe to show. */
export async function mintToken(env, configPath) {
  if (!hasUsableKey(env)) {
    throw new HttpError(500, "NUANCELABS_API_KEY is not set: put your nk_ key in nuance_based/.env, then press Start again.");
  }
  const apiKey = env.NUANCELABS_API_KEY;
  // Every message and warning that leaves the server passes through here: the
  // full key is replaced first, then the text is shortened, so the cut can't
  // expose a piece of it. (A masked echo such as "nk_ab12…" is left as is: a
  // prefix is what key dashboards show, not the secret.)
  const scrub = (text, max = 500) => String(text).replaceAll(apiKey, "nk_[redacted]").slice(0, max);
  try {
    const { token, warnings } = await requestToken(env, configPath);
    // JSON.stringify can't throw on parsed JSON, unlike String() on {"toString": 1}.
    const asText = (warning) => (typeof warning === "string" ? warning : JSON.stringify(warning));
    return { token, warnings: warnings.map((warning) => scrub(asText(warning))) };
  } catch (error) {
    throw new HttpError(error.status ?? 500, scrub(error.message));
  }
}

// Messages here may quote Nuance's answer in full; mintToken scrubs them.
async function requestToken(env, configPath) {
  const apiKey = env.NUANCELABS_API_KEY;
  const config = JSON.parse(await readFile(configPath, "utf8"));
  // The config's end_user_id is a placeholder; each deployment runs as one fixed
  // id. Unset falls back to "local-dev" for the dev server; server.js refuses to
  // start without its own id, so production never uses the fallback.
  config.end_user_id = env.NUANCE_END_USER_ID || "local-dev";
  if (!END_USER_ID_RE.test(config.end_user_id)) {
    throw new HttpError(500, "NUANCE_END_USER_ID may only use letters, digits and _ . : - (max 128); never an email address or a name.");
  }
  // 0 = calm, 1 = default, 2 = expressive. A value in the config wins.
  config.expressiveness ??= 0.3;

  const apiUrl = apiUrlFrom(env.NUANCE_API_URL);
  if (apiUrl === null) {
    throw new HttpError(500, "NUANCE_API_URL must be https://api.nuancelabs.ai/… (plain http only to this machine), or left out.");
  }
  const timeoutMs = timeoutMsFrom(env.NUANCE_TIMEOUT_MS);
  if (timeoutMs === null) {
    throw new HttpError(500, "NUANCE_TIMEOUT_MS must be a whole number of milliseconds from 1 to 300000.");
  }
  let response, text;
  try {
    response = await fetch(apiUrl, {
      method: "POST",
      headers: { Authorization: `Bearer ${apiKey}`, "Content-Type": "application/json" },
      body: JSON.stringify(config),
      redirect: "error", // never resend the key to wherever a redirect points
      signal: AbortSignal.timeout(timeoutMs),
    });
    text = await response.text();
  } catch (error) {
    if (error.name === "TimeoutError") {
      throw new HttpError(504, `Nuance at ${apiUrl} did not answer within ${timeoutMs / 1000} s.`);
    }
    throw new HttpError(502, `Couldn't reach Nuance at ${apiUrl}: ${error.cause?.message ?? error.message}`);
  }
  if (!response.ok) throw new HttpError(502, `Nuance refused the session token (HTTP ${response.status}): ${text}`);
  let body;
  try {
    body = JSON.parse(text);
  } catch {
    throw new HttpError(502, `Nuance answered with something other than JSON: ${text}`);
  }
  if (typeof body?.token !== "string" || !body.token) throw new HttpError(502, "Nuance answered without a token.");
  return { token: body.token, warnings: Array.isArray(body.warnings) ? body.warnings : [] };
}
