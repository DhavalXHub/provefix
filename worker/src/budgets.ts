import { DurableObject } from "cloudflare:workers";

export const RUN_LIMITS = { requests: 25, inputTokens: 200_000, minutes: 45 };
/** Below the 10,000 neurons that are free each day, so that Provefix stops before Cloudflare does. */
export const NEURONS_PER_DAY = 9_000;

export type Spend = "ok" | "unknown" | "expired" | "used up";
type RunState = { hash: string; expires: number; requests: number; inputTokens: number };

async function sha256(text: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** The token and the limits of one run. There is one object for each run. */
export class RunBudget extends DurableObject<Env> {
  /** Give out the token of this run. This works once. */
  async start(): Promise<string | null> {
    if (await this.ctx.storage.get("run")) return null;
    const secret = Array.from(crypto.getRandomValues(new Uint8Array(32)), (byte) => byte.toString(16).padStart(2, "0")).join("");
    const expires = Date.now() + RUN_LIMITS.minutes * 60_000;
    await this.ctx.storage.put<RunState>("run", { hash: await sha256(secret), expires, requests: 0, inputTokens: 0 });
    await this.ctx.storage.setAlarm(expires + 24 * 60 * 60_000);
    return secret;
  }

  async check(secret: string): Promise<Spend> {
    const run = await this.ctx.storage.get<RunState>("run");
    if (!run || run.hash !== (await sha256(secret))) return "unknown";
    return run.expires < Date.now() ? "expired" : "ok";
  }

  /** Count one request before it is made. */
  async spend(secret: string): Promise<Spend> {
    const state = await this.check(secret);
    const run = await this.ctx.storage.get<RunState>("run");
    if (state !== "ok" || !run) return state;
    if (run.requests >= RUN_LIMITS.requests || run.inputTokens >= RUN_LIMITS.inputTokens) return "used up";
    await this.ctx.storage.put<RunState>("run", { ...run, requests: run.requests + 1 });
    return "ok";
  }

  async count(inputTokens: number): Promise<void> {
    const run = await this.ctx.storage.get<RunState>("run");
    if (run) await this.ctx.storage.put<RunState>("run", { ...run, inputTokens: run.inputTokens + inputTokens });
  }

  override async alarm(): Promise<void> {
    await this.ctx.storage.deleteAll();
  }
}

/** The neurons that all runs together used today. There is one object for each day. */
export class DayBudget extends DurableObject<Env> {
  async left(): Promise<number> {
    return NEURONS_PER_DAY - ((await this.ctx.storage.get<number>("neurons")) ?? 0);
  }

  async count(neurons: number): Promise<void> {
    await this.ctx.storage.put("neurons", NEURONS_PER_DAY - (await this.left()) + neurons);
    await this.ctx.storage.setAlarm(Date.now() + 2 * 24 * 60 * 60_000);
  }

  override async alarm(): Promise<void> {
    await this.ctx.storage.deleteAll();
  }
}
