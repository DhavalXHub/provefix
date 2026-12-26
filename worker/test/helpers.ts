import { applyD1Migrations, createExecutionContext, waitOnExecutionContext } from "cloudflare:test";
import { env } from "cloudflare:workers";
import { vi } from "vitest";

import { forgetKeys } from "../src/identity";
import app from "../src/index";

const RSA = { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]) };
const pair = (await crypto.subtle.generateKey(RSA, true, ["sign", "verify"])) as CryptoKeyPair;
const stranger = (await crypto.subtle.generateKey(RSA, true, ["sign", "verify"])) as CryptoKeyPair;

const encode = (value: Uint8Array | object): string => {
  const data = value instanceof Uint8Array ? value : new TextEncoder().encode(JSON.stringify(value));
  return btoa(String.fromCharCode(...data)).replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
};

let lastRun = 1000;

export function claims(changes: Record<string, unknown> = {}): Record<string, unknown> {
  const now = Math.floor(Date.now() / 1000);
  lastRun += 1;
  return {
    iss: "https://token.actions.githubusercontent.com",
    aud: "provefix",
    exp: now + 300,
    nbf: now - 10,
    repository: "DhavalXHub/provefix-playground",
    repository_owner_id: "207077026",
    job_workflow_ref: "DhavalXHub/provefix/.github/workflows/fix.yml@refs/heads/main",
    run_id: String(lastRun),
    run_attempt: "1",
    ...changes,
  };
}

export async function identityToken(body: object, options: { alg?: string; kid?: string; forged?: boolean } = {}): Promise<string> {
  const text = `${encode({ alg: options.alg ?? "RS256", kid: options.kid ?? "test-key", typ: "JWT" })}.${encode(body)}`;
  const key = options.forged ? stranger.privateKey : pair.privateKey;
  return `${text}.${encode(new Uint8Array(await crypto.subtle.sign(RSA.name, key, new TextEncoder().encode(text))))}`;
}

/** Answer the request for GitHub's public keys with the key of this test. Nothing leaves the machine. */
export async function githubKeys(): Promise<void> {
  forgetKeys();
  const key = { ...((await crypto.subtle.exportKey("jwk", pair.publicKey)) as JsonWebKey), kid: "test-key" };
  vi.stubGlobal("fetch", async (address: string) => {
    if (address !== "https://token.actions.githubusercontent.com/.well-known/jwks") throw new Error(`unexpected request: ${address}`);
    return Response.json({ keys: [key] });
  });
}

/** A stand-in for Workers AI, because tests must not use the free daily limit. */
export function fakeAi(usage = { prompt_tokens: 100, completion_tokens: 10 }) {
  return { run: vi.fn(async (_model: string, _question: Record<string, unknown>) => ({ choices: [{ message: { content: "hi" } }], usage })) };
}

export async function send(path: string, init: RequestInit = {}, changes: object = {}): Promise<Response> {
  const context = createExecutionContext();
  const answer = await app.fetch(new Request(`https://provefix.test${path}`, init), { ...env, AI: fakeAi(), ...changes } as unknown as Env, context);
  await waitOnExecutionContext(context);
  return answer;
}

export const bearer = (token: string) => ({ Authorization: `Bearer ${token}` });

export async function startRun(changes: Record<string, unknown> = {}): Promise<{ run: string; token: string }> {
  const answer = await send("/token", { method: "POST", headers: bearer(await identityToken(claims(changes))) });
  if (answer.status !== 200) throw new Error(`no token: ${answer.status} ${await answer.text()}`);
  return answer.json();
}

export async function migrate(): Promise<void> {
  await applyD1Migrations(env.DB, (env as unknown as { MIGRATIONS: Parameters<typeof applyD1Migrations>[1] }).MIGRATIONS);
}
