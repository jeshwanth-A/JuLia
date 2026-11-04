// End to end for POST /provider/chat against a fake OpenAI-compatible upstream on a random port.
import { afterAll, beforeAll, describe, expect, test } from "bun:test"
import { Hono } from "hono"
import os from "os"
import path from "path"
import fs from "fs"

let upstream: ReturnType<typeof Bun.serve>
let upstreamAborts = 0
let app: Hono
let Instance: typeof import("../../project/instance").Instance
let dir: string

beforeAll(async () => {
  upstream = Bun.serve({
    port: 0,
    hostname: "127.0.0.1",
    async fetch(req) {
      const body: any = await req.json().catch(() => ({}))
      req.signal.addEventListener("abort", () => upstreamAborts++)
      if (body.model === "boom") {
        return new Response(JSON.stringify({ error: { message: "upstream exploded" } }), { status: 503 })
      }
      if (body.model === "slow") await new Promise((r) => setTimeout(r, 15_000))
      return Response.json({
        id: "x",
        object: "chat.completion",
        created: 1,
        model: body.model,
        choices: [{ index: 0, message: { role: "assistant", content: "hello" }, finish_reason: "stop" }],
        usage: { prompt_tokens: 1, completion_tokens: 1, total_tokens: 2 },
      })
    },
  })
  // Models carry no `id` on purpose: a config model without one must not break the whole provider list.
  process.env.OPENCODE_CONFIG_CONTENT = JSON.stringify({
    provider: {
      faketest: {
        name: "Fake",
        npm: "@ai-sdk/openai-compatible",
        options: { baseURL: `http://127.0.0.1:${upstream.port}/v1`, apiKey: "test" },
        models: { ok: { name: "ok" }, boom: { name: "boom" }, slow: { name: "slow" } },
      },
    },
  })
  dir = fs.mkdtempSync(path.join(os.tmpdir(), "chat-route-"))
  ;({ Instance } = await import("../../project/instance"))
  const { ProviderRoutes } = await import("./provider")
  app = new Hono().route("/provider", ProviderRoutes())
})

afterAll(() => {
  upstream?.stop(true)
  delete process.env.OPENCODE_CONFIG_CONTENT
  fs.rmSync(dir, { recursive: true, force: true })
})

const chat = (body: unknown, init: RequestInit = {}) =>
  Instance.provide({
    directory: dir,
    fn: () =>
      app.request("/provider/chat", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: typeof body === "string" ? body : JSON.stringify(body),
        ...init,
      }),
  })
const ask = (modelID: string, extra: object = {}, providerID = "faketest") =>
  chat({ providerID, modelID, messages: [{ role: "user", content: "hi" }], ...extra })

describe("POST /provider/chat", () => {
  test("happy path answers text, usage and toolCalls", async () => {
    const res = await ask("ok")
    expect(res.status).toBe(200)
    const body = await res.json()
    expect(body.text).toBe("hello")
    expect(body.toolCalls).toEqual([])
  })
  test("malformed JSON is 400 with a message", async () => {
    const res = await chat("{bad")
    expect(res.status).toBe(400)
    expect((await res.json()).message).toContain("not valid JSON")
  })
  test("missing fields is 400 with a message", async () => {
    const res = await chat({})
    expect(res.status).toBe(400)
    expect((await res.json()).message).toContain("providerID")
  })
  test("unknown provider and unknown model are 404 with a clear message", async () => {
    for (const res of [await ask("ok", {}, "no-such-provider"), await ask("no-such-model")]) {
      expect(res.status).toBe(404)
      expect((await res.json()).message).toContain("Unknown provider or model")
    }
  })
  test("an upstream 5xx passes its status and its message through", async () => {
    const res = await ask("boom")
    expect(res.status).toBe(503)
    expect((await res.json()).message).toContain("upstream exploded")
  })
  test("a slow upstream times out as 504 and the upstream call is cancelled", async () => {
    const before = upstreamAborts
    const res = await ask("slow", { timeoutSeconds: 1 })
    expect(res.status).toBe(504)
    expect((await res.json()).message).toContain("did not answer within 1s")
    await Bun.sleep(100)
    expect(upstreamAborts).toBeGreaterThan(before)
  })
  test("a client that goes away cancels the upstream call", async () => {
    const before = upstreamAborts
    const client = new AbortController()
    const res = chat(
      { providerID: "faketest", modelID: "slow", timeoutSeconds: 30, messages: [{ role: "user", content: "hi" }] },
      { signal: client.signal },
    )
    await Bun.sleep(500)
    client.abort()
    const out = await res.catch(() => null)
    if (out) expect(out.status).toBe(499)
    await Bun.sleep(200)
    expect(upstreamAborts).toBeGreaterThan(before)
  }, 20_000)
})
