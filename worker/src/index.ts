/** Provefix gateway: AI models for runs that prove who they are, run records in D1, and the public website. */

import { type Context, Hono } from "hono";
import { bodyLimit } from "hono/body-limit";
import { createMiddleware } from "hono/factory";
import { HTTPException } from "hono/http-exception";

import { Refused, identify } from "./identity";

export { DayBudget, RunBudget } from "./budgets";

/** Neurons for one million tokens. https://developers.cloudflare.com/workers-ai/platform/pricing/ */
const MODELS: Record<string, { input: number; output: number }> = {
  "@cf/zai-org/glm-4.7-flash": { input: 5_500, output: 36_400 },
  "@cf/openai/gpt-oss-20b": { input: 18_182, output: 27_273 },
  "@cf/openai/gpt-oss-120b": { input: 31_818, output: 68_182 },
};
const MAX_ANSWER_TOKENS = 4_000;
const MAX_PARTS = 40;
const RUN_ID = /^[A-Za-z0-9._-]{1,120}$/;

type App = { Bindings: Env; Variables: { requestId: string; run: string; secret: string } };
const app = new Hono<App>();

app.use(async (c, next) => {
  const requestId = crypto.randomUUID();
  c.set("requestId", requestId);
  await next();
  c.header("X-Request-Id", requestId);
  c.header("X-Content-Type-Options", "nosniff");
  c.header("Referrer-Policy", "no-referrer");
  console.log(JSON.stringify({ requestId, method: c.req.method, path: c.req.path, status: c.res.status }));
});

app.onError((error, c) => {
  if (error instanceof HTTPException) return problem(c, error.status, error.message);
  console.error(JSON.stringify({ requestId: c.get("requestId"), error: String(error) }));
  return problem(c, 500, "Something broke. The request id finds it in the logs.");
});

function problem(c: Context<App>, status: number, message: string): Response {
  return Response.json(
    { error: { message, request_id: c.get("requestId") } },
    { status, headers: { "X-Request-Id": c.get("requestId") } },
  );
}

/** Let a request pass only with the token of a run that is still going. */
const signedIn = createMiddleware<App>(async (c, next) => {
  const [run, secret] = (c.req.header("Authorization")?.replace(/^Bearer /, "") ?? "").split(":");
  if (!run || !secret || !RUN_ID.test(run)) throw new HTTPException(401, { message: "A run token is missing." });
  const state = await c.env.RUN_BUDGET.getByName(run).check(secret);
  if (state !== "ok") throw new HTTPException(401, { message: `The run token is ${state}.` });
  c.set("run", run);
  c.set("secret", secret);
  await next();
});

app.get("/health", async (c) => {
  await c.env.DB.prepare("SELECT 1").first();
  return c.json({ ok: true, ai: c.env.AI_ENABLED === "true" });
});

app.get("/index.json", async (c) => {
  const { results } = await c.env.DB.prepare("SELECT summary FROM runs ORDER BY started_at DESC LIMIT 200").all<{ summary: string }>();
  return c.body(`[${results.map((row) => row.summary).join(",")}]`, 200, { "Content-Type": "application/json" });
});

app.get("/runs/:file{.+\\.json}", async (c) => {
  const id = c.req.param("file").slice(0, -".json".length);
  if (!RUN_ID.test(id)) throw new HTTPException(404, { message: "There is no such run." });
  const { results } = await c.env.DB.prepare(
    "SELECT body FROM run_parts JOIN runs ON runs.id = run_id WHERE run_id = ? ORDER BY part",
  )
    .bind(id)
    .all<{ body: string }>();
  if (results.length === 0) throw new HTTPException(404, { message: "There is no such run." });
  return c.body(results.map((row) => row.body).join(""), 200, { "Content-Type": "application/json" });
});

app.post("/token", async (c) => {
  const token = c.req.header("Authorization")?.replace(/^Bearer /, "") ?? "";
  try {
    const { run } = await identify(token, {
      ownerId: c.env.OWNER_ID,
      workflow: c.env.WORKFLOW,
      repositories: c.env.REPOSITORIES.split(","),
    });
    const secret = await c.env.RUN_BUDGET.getByName(run).start();
    if (!secret) throw new HTTPException(409, { message: "This run already has a token." });
    return c.json({ run, token: `${run}:${secret}` });
  } catch (error) {
    if (error instanceof Refused) throw new HTTPException(401, { message: `The GitHub identity was refused: ${error.message}.` });
    throw error;
  }
});

app.post("/v1/chat/completions", signedIn, bodyLimit({ maxSize: 200_000 }), async (c) => {
  if (c.env.AI_ENABLED !== "true") throw new HTTPException(503, { message: "AI calls are switched off." });
  const body = await c.req.json<Record<string, unknown>>().catch(() => ({}) as Record<string, unknown>);
  const model = String(body.model);
  const price = Object.hasOwn(MODELS, model) ? MODELS[model] : undefined;
  if (!price || !Array.isArray(body.messages)) throw new HTTPException(400, { message: "The model or the messages are not valid." });

  const day = c.env.DAY_BUDGET.getByName(new Date().toISOString().slice(0, 10));
  if ((await day.left()) <= 0) throw new HTTPException(429, { message: "Today's free AI limit is used up. It resets at 00:00 UTC." });
  const run = c.env.RUN_BUDGET.getByName(c.get("run"));
  const state = await run.spend(c.get("secret"));
  if (state !== "ok") throw new HTTPException(429, { message: "This run has used up its limit." });

  const { messages, tools, tool_choice, response_format, temperature } = body;
  const question = {
    messages, tools, tool_choice, response_format, temperature,
    max_tokens: Math.min(Number(body.max_tokens) || MAX_ANSWER_TOKENS, MAX_ANSWER_TOKENS),
  };
  const answer = (await c.env.AI.run(model as keyof AiModels, question as never)) as {
    usage?: { prompt_tokens?: number; completion_tokens?: number };
  };
  const input = answer.usage?.prompt_tokens ?? 0;
  const output = answer.usage?.completion_tokens ?? 0;
  c.executionCtx.waitUntil(
    Promise.all([run.count(input), day.count((input * price.input + output * price.output) / 1_000_000)]),
  );
  return c.json({ model, ...answer });
});

app.put("/runs/:id/parts/:part", signedIn, bodyLimit({ maxSize: 100_000 }), async (c) => {
  const part = Number(c.req.param("part"));
  if (c.req.param("id") !== c.get("run")) throw new HTTPException(403, { message: "This token belongs to another run." });
  if (!Number.isInteger(part) || part < 0 || part >= MAX_PARTS) throw new HTTPException(400, { message: "The part number is not valid." });
  await c.env.DB.prepare("INSERT OR REPLACE INTO run_parts (run_id, part, body) VALUES (?, ?, ?)")
    .bind(c.get("run"), part, await c.req.text())
    .run();
  return c.body(null, 204);
});

app.put("/runs/:id/summary", signedIn, bodyLimit({ maxSize: 4_000 }), async (c) => {
  if (c.req.param("id") !== c.get("run")) throw new HTTPException(403, { message: "This token belongs to another run." });
  const summary = await c.req.json<Record<string, unknown>>().catch(() => ({}) as Record<string, unknown>);
  if (summary.id !== c.get("run") || typeof summary.started_at !== "string") {
    throw new HTTPException(400, { message: "The summary is not valid." });
  }
  await c.env.DB.prepare("INSERT OR REPLACE INTO runs (id, started_at, summary) VALUES (?, ?, ?)")
    .bind(c.get("run"), summary.started_at, JSON.stringify(summary))
    .run();
  return c.body(null, 204);
});

app.notFound((c) => problem(c, 404, "This address does not exist."));

export default app;
