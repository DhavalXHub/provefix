import { runInDurableObject } from "cloudflare:test";
import { env } from "cloudflare:workers";
import { beforeAll, beforeEach, describe, expect, test } from "vitest";

import { type DayBudget, NEURONS_PER_DAY, RUN_LIMITS, type RunBudget } from "../src/budgets";
import app from "../src/index";
import { bearer, claims, fakeAi, githubKeys, identityToken, migrate, send, startRun } from "./helpers";

const MODEL = "@cf/zai-org/glm-4.7-flash";
const question = (changes: object = {}) => JSON.stringify({ model: MODEL, messages: [{ role: "user", content: "hello" }], ...changes });
const ask = (token: string, changes: object = {}, settings: object = {}) =>
  send("/v1/chat/completions", { method: "POST", headers: bearer(token), body: question(changes) }, settings);

beforeAll(migrate);
beforeEach(githubKeys);

describe("who may start a run", () => {
  test("a job of the Provefix workflow gets a token, once", async () => {
    const identity = await identityToken(claims({ run_id: "77" }));
    const first = await send("/token", { method: "POST", headers: bearer(identity) });
    expect(first.status).toBe(200);
    expect(await first.json()).toMatchObject({ run: "provefix-playground-77-1" });
    expect((await send("/token", { method: "POST", headers: bearer(identity) })).status).toBe(409);
  });

  const now = Math.floor(Date.now() / 1000);
  test.each([
    ["another owner", { repository_owner_id: "1" }],
    ["another repository of the same owner", { repository: "DhavalXHub/other" }],
    ["another workflow", { job_workflow_ref: "DhavalXHub/provefix-playground/.github/workflows/tests.yml@refs/heads/main" }],
    ["a workflow with a similar name", { job_workflow_ref: "DhavalXHub/provefix/.github/workflows/fix.yml.evil.yml@main" }],
    ["another audience", { aud: "sts.amazonaws.com" }],
    ["another issuer", { iss: "https://evil.example" }],
    ["an old token", { exp: now - 3600 }],
    ["a token without an end", { exp: undefined }],
    ["a token from the future", { nbf: now + 3600 }],
    ["a strange run number", { run_id: "1/../../x" }],
  ])("%s is refused", async (_name, changes) => {
    expect((await send("/token", { method: "POST", headers: bearer(await identityToken(claims(changes))) })).status).toBe(401);
  });

  test.each([
    ["a forged signature", { forged: true }],
    ["no algorithm", { alg: "none" }],
    ["another algorithm", { alg: "HS256" }],
    ["an unknown key", { kid: "other" }],
  ])("%s is refused", async (_name, options) => {
    expect((await send("/token", { method: "POST", headers: bearer(await identityToken(claims(), options)) })).status).toBe(401);
  });

  test.each(["", "x", "a.b", "a.b.c", "a.b.c.d", "e30.e30.e30"])("the text %j is refused", async (text) => {
    expect((await send("/token", { method: "POST", headers: bearer(text) })).status).toBe(401);
  });
});

describe("AI calls", () => {
  test("a run gets an answer, and only known fields reach the model", async () => {
    const { token } = await startRun();
    const AI = fakeAi();
    const answer = await ask(token, { max_tokens: 1_000_000, stream: true, secret: "x" }, { AI });
    expect(answer.status).toBe(200);
    expect(await answer.json()).toMatchObject({ model: MODEL, choices: [{ message: { content: "hi" } }] });
    const [model, sent] = AI.run.mock.calls[0]!;
    expect(model).toBe(MODEL);
    expect(sent).toMatchObject({ max_tokens: 4_000 });
    expect(sent).not.toHaveProperty("stream");
    expect(sent).not.toHaveProperty("secret");
  });

  test("no call without a valid run token", async () => {
    const { run, token } = await startRun();
    const other = await startRun();
    const AI = fakeAi();
    for (const wrong of ["", "x", `${run}:`, `${run}:${"0".repeat(64)}`, `${run}:${other.token.split(":")[1]}`, `nobody:${token.split(":")[1]}`]) {
      expect((await ask(wrong, {}, { AI })).status).toBe(401);
    }
    expect(AI.run).not.toHaveBeenCalled();
  });

  test("no address starts an AI call for a visitor without a token", async () => {
    const AI = fakeAi();
    const addresses = new Set(app.routes.map((route) => route.path).filter((path) => path !== "/*"));
    expect(addresses.size).toBe(7);
    for (const address of addresses) {
      const path = address.replace(":file{.+\\.json}", "x.json").replace(":id", "x").replace(":part", "0");
      for (const method of ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]) {
        const answer = await send(path, { method, ...(method !== "GET" && { body: question() }) }, { AI });
        expect(answer.status, `${method} ${path}`).toBeOneOf(["/health", "/index.json"].includes(path) && method === "GET" ? [200] : [401, 404]);
      }
    }
    expect(AI.run).not.toHaveBeenCalled();
  });

  test("a token stops working when its time is over", async () => {
    const { run, token } = await startRun();
    await runInDurableObject(env.RUN_BUDGET.getByName(run), async (_object: RunBudget, state) => {
      const saved = (await state.storage.get<object>("run"))!;
      await state.storage.put("run", { ...saved, expires: Date.now() - 1 });
    });
    expect((await ask(token)).status).toBe(401);
  });

  test("the secret itself is not stored", async () => {
    const { run, token } = await startRun();
    await runInDurableObject(env.RUN_BUDGET.getByName(run), async (_object: RunBudget, state) => {
      expect(JSON.stringify([...(await state.storage.list()).values()])).not.toContain(token.split(":")[1]);
    });
  });

  test("a run cannot make more requests than its limit, even at the same moment", async () => {
    const { token } = await startRun();
    const AI = fakeAi();
    const answers = await Promise.all(Array.from({ length: RUN_LIMITS.requests + 10 }, () => ask(token, {}, { AI })));
    expect(answers.filter((answer) => answer.status === 200)).toHaveLength(RUN_LIMITS.requests);
    expect(answers.filter((answer) => answer.status === 429)).toHaveLength(10);
    expect(AI.run).toHaveBeenCalledTimes(RUN_LIMITS.requests);
  });

  test("a run cannot read more tokens than its limit", async () => {
    const { token } = await startRun();
    const AI = fakeAi({ prompt_tokens: RUN_LIMITS.inputTokens, completion_tokens: 1 });
    expect((await ask(token, {}, { AI })).status).toBe(200);
    expect((await ask(token, {}, { AI })).status).toBe(429);
  });

  test("all runs together stop before the free daily limit", async () => {
    const { token } = await startRun();
    const day = env.DAY_BUDGET.getByName(new Date().toISOString().slice(0, 10));
    const used = NEURONS_PER_DAY - (await day.left());
    await day.count(NEURONS_PER_DAY);
    const AI = fakeAi();
    const answer = await ask(token, {}, { AI });
    expect(answer.status).toBe(429);
    expect(await answer.text()).toContain("free AI limit");
    expect(AI.run).not.toHaveBeenCalled();
    await runInDurableObject(day, async (_object: DayBudget, state) => void (await state.storage.put("neurons", used)));
  });

  test("the switch turns every AI call off", async () => {
    const { token } = await startRun();
    const AI = fakeAi();
    expect((await ask(token, {}, { AI, AI_ENABLED: "false" })).status).toBe(503);
    expect(AI.run).not.toHaveBeenCalled();
  });

  test.each([
    ["an unknown model", { model: "@cf/expensive/model" }],
    ["a model name from the object prototype", { model: "constructor" }],
    ["no messages", { messages: undefined }],
  ])("%s is refused", async (_name, changes) => {
    const { token } = await startRun();
    expect((await ask(token, changes)).status).toBe(400);
  });

  test("a very long question is refused", async () => {
    const { token } = await startRun();
    expect((await ask(token, { messages: [{ role: "user", content: "x".repeat(210_000) }] })).status).toBe(413);
  });

  test("a failing model gives an error without details", async () => {
    const { token } = await startRun();
    const AI = { run: async () => Promise.reject(new Error("internal secret detail")) };
    const answer = await ask(token, {}, { AI });
    expect(answer.status).toBe(500);
    const text = await answer.text();
    expect(text).not.toContain("secret detail");
    expect(JSON.parse(text).error.request_id).toBe(answer.headers.get("X-Request-Id"));
  });
});

describe("run records", () => {
  const save = (run: string, token: string, path: string, body: string) =>
    send(`/runs/${run}/${path}`, { method: "PUT", headers: bearer(token), body });

  test("a run saves its record in parts, and everybody can read it", async () => {
    const { run, token } = await startRun();
    const record = JSON.stringify({ record: { id: run, text: "é".repeat(100) } });
    const summary = { id: run, started_at: "2026-12-01T00:00:00Z", status: "proven" };
    expect((await save(run, token, "parts/0", record.slice(0, 50))).status).toBe(204);
    expect((await save(run, token, "parts/1", record.slice(50))).status).toBe(204);
    expect((await send(`/runs/${run}.json`)).status).toBe(404);
    expect((await save(run, token, "summary", JSON.stringify(summary))).status).toBe(204);
    expect(await (await send(`/runs/${run}.json`)).text()).toBe(record);
    expect(await (await send("/index.json")).json()).toContainEqual(summary);
  });

  test("a run cannot write the record of another run", async () => {
    const mine = await startRun();
    const other = await startRun();
    expect((await save(other.run, mine.token, "parts/0", "{}")).status).toBe(403);
    expect((await save(other.run, mine.token, "summary", "{}")).status).toBe(403);
    expect((await save(mine.run, mine.token, "summary", JSON.stringify({ id: other.run, started_at: "x" }))).status).toBe(400);
  });

  test("nobody writes without a token", async () => {
    expect((await save("x", "", "parts/0", "{}")).status).toBe(401);
  });

  test("the size and the number of parts are limited", async () => {
    const { run, token } = await startRun();
    expect((await save(run, token, "parts/40", "{}")).status).toBe(400);
    expect((await save(run, token, "parts/-1", "{}")).status).toBe(400);
    expect((await save(run, token, "parts/0", "x".repeat(100_001))).status).toBe(413);
  });

  test.each(["/runs/'%20OR%201=1.json", "/runs/..%2F..%2Fx.json", "/runs/nothing.json", "/nothing", "/runs/"])("%s is not found", async (path) => {
    expect((await send(path)).status).toBe(404);
  });
});

test("the health check reports the switch, and every answer has a request id", async () => {
  const answer = await send("/health");
  expect(await answer.json()).toEqual({ ok: true, ai: true });
  expect(answer.headers.get("X-Request-Id")).toMatch(/^[0-9a-f-]{36}$/);
  expect(await (await send("/health", {}, { AI_ENABLED: "false" })).json()).toEqual({ ok: true, ai: false });
});
