/** Checks the identity token that GitHub gives to a workflow job. */

const ISSUER = "https://token.actions.githubusercontent.com";
const AUDIENCE = "provefix";
const CLOCK_SKEW = 30;
const KEYS_KEEP_MS = 60 * 60 * 1000;

export type Identity = { repository: string; run: string };

type Settings = { ownerId: string; workflow: string; repositories: string[] };
type Key = JsonWebKey & { kid: string };

export class Refused extends Error {}

let cached: { keys: Key[]; until: number } | undefined;

export function forgetKeys(): void {
  cached = undefined;
}

async function publicKey(kid: string): Promise<CryptoKey> {
  if (!cached || cached.until < Date.now() || !cached.keys.some((key) => key.kid === kid)) {
    const answer = await fetch(`${ISSUER}/.well-known/jwks`, { headers: { "User-Agent": "provefix" } });
    if (!answer.ok) throw new Error(`GitHub's keys did not load: ${answer.status}`);
    const { keys } = (await answer.json()) as { keys: Key[] };
    cached = { keys, until: Date.now() + KEYS_KEEP_MS };
  }
  const key = cached.keys.find((candidate) => candidate.kid === kid);
  if (!key) throw new Refused("unknown key");
  return crypto.subtle.importKey("jwk", key, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
}

function bytes(base64url: string): Uint8Array<ArrayBuffer> {
  const text = atob(base64url.replaceAll("-", "+").replaceAll("_", "/"));
  return Uint8Array.from(text, (char) => char.charCodeAt(0));
}

function json(part: string): Record<string, unknown> {
  try {
    const value: unknown = JSON.parse(new TextDecoder().decode(bytes(part)));
    if (value && typeof value === "object") return value as Record<string, unknown>;
  } catch {
    throw new Refused("not a token");
  }
  throw new Refused("not a token");
}

export async function identify(token: string, settings: Settings): Promise<Identity> {
  const [head, body, signature, ...rest] = token.split(".");
  if (!head || !body || !signature || rest.length > 0) throw new Refused("not a token");
  const { alg, kid } = json(head);
  if (alg !== "RS256" || typeof kid !== "string") throw new Refused("wrong algorithm");
  const key = await publicKey(kid);
  const signed = new TextEncoder().encode(`${head}.${body}`);
  if (!(await crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, bytes(signature), signed))) throw new Refused("wrong signature");

  const claims = json(body);
  const now = Date.now() / 1000;
  if (claims.iss !== ISSUER) throw new Refused("wrong issuer");
  if (claims.aud !== AUDIENCE) throw new Refused("wrong audience");
  if (typeof claims.exp !== "number" || claims.exp < now - CLOCK_SKEW) throw new Refused("expired");
  if (typeof claims.nbf !== "number" || claims.nbf > now + CLOCK_SKEW) throw new Refused("not valid yet");
  if (claims.repository_owner_id !== settings.ownerId) throw new Refused("wrong owner");
  const repository = String(claims.repository);
  if (!settings.repositories.includes(repository)) throw new Refused("wrong repository");
  if (!String(claims.job_workflow_ref).startsWith(settings.workflow)) throw new Refused("wrong workflow");
  const name = repository.split("/")[1];
  if (!/^\d+$/.test(String(claims.run_id)) || !/^\d+$/.test(String(claims.run_attempt))) throw new Refused("wrong run");
  return { repository, run: `${name}-${String(claims.run_id)}-${String(claims.run_attempt)}` };
}
