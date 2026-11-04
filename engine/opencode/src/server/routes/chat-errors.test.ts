import { describe, expect, test } from "bun:test"
import { Hono } from "hono"
import { validator } from "hono-openapi"
import { APICallError } from "ai"
import z from "zod"
import { chatAbortSignal, chatFailure, invalidRequestHook, rejectMalformedJson } from "./chat-errors"

const ctx = { providerID: "cp", modelID: "m1", timeoutSeconds: 30, timedOut: false, clientAborted: false }

function apiError(init: { statusCode?: number; responseBody?: string; message?: string }) {
  return new APICallError({
    message: init.message ?? "boom",
    url: "http://upstream/x",
    requestBodyValues: {},
    statusCode: init.statusCode,
    responseBody: init.responseBody,
  })
}

describe("chatFailure", () => {
  test("timeout answers 504 and names the model and budget", () => {
    const out = chatFailure(new DOMException("The operation timed out.", "TimeoutError"), { ...ctx, timedOut: true })
    expect(out.status).toBe(504)
    expect(out.message).toContain("cp/m1")
    expect(out.message).toContain("30s")
  })
  test("client abort answers 499", () => {
    const out = chatFailure(new DOMException("aborted", "AbortError"), { ...ctx, clientAborted: true })
    expect(out.status).toBe(499)
  })
  test("unknown model is a 404 that says so and lists suggestions", () => {
    const err = Object.assign(new Error("ProviderModelNotFoundError"), {
      name: "ProviderModelNotFoundError",
      data: { providerID: "cp", modelID: "m1", suggestions: ["m2"] },
    })
    const out = chatFailure(err, ctx)
    expect(out.status).toBe(404)
    expect(out.message).toContain("Unknown provider or model cp/m1")
    expect(out.message).toContain("m2")
  })
  test("provider init failure carries the cause", () => {
    const err = Object.assign(new Error("ProviderInitError", { cause: new Error("no key") }), { name: "ProviderInitError" })
    const out = chatFailure(err, ctx)
    expect(out.status).toBe(502)
    expect(out.message).toContain("no key")
  })
  test("upstream status and the OpenRouter hint pass through", () => {
    const body = JSON.stringify({ error: { metadata: { raw: "rate-limited upstream", remedy_hint: "retry" } } })
    const out = chatFailure(apiError({ statusCode: 429, responseBody: body, message: "Provider returned error" }), ctx)
    expect(out.status).toBe(429)
    expect(out.message).toBe("Provider returned error: rate-limited upstream retry")
  })
  test("upstream unreachable (no status) is 502, not the caller's fault", () => {
    expect(chatFailure(apiError({ message: "Cannot connect to API" }), ctx).status).toBe(502)
  })
  test("non-JSON upstream body is trimmed to 500 chars", () => {
    const out = chatFailure(apiError({ statusCode: 500, responseBody: "x".repeat(900) }), ctx)
    expect(out.message.length).toBeLessThan(520)
  })
  test("bad input errors are 400, unexpected errors are 500 with a message", () => {
    const bad = Object.assign(new Error("bad prompt"), { name: "AI_InvalidPromptError" })
    expect(chatFailure(bad, ctx)).toEqual({ status: 400, message: "bad prompt" })
    expect(chatFailure(new TypeError("x is undefined"), ctx)).toEqual({ status: 500, message: "x is undefined" })
    expect(chatFailure("weird", ctx)).toEqual({ status: 500, message: "Failed to run cp/m1." })
  })
})

describe("request guards (same wiring as POST /provider/chat)", () => {
  const app = new Hono().post(
    "/chat",
    rejectMalformedJson,
    validator("json", z.object({ providerID: z.string().min(1), n: z.number().optional() }), invalidRequestHook),
    (c) => c.json({ ok: true, providerID: c.req.valid("json").providerID }),
  )
  const post = (body: BodyInit | undefined, type: string | null = "application/json") =>
    app.request("/chat", { method: "POST", body, headers: type ? { "content-type": type } : {} })

  test("malformed JSON is a 400 JSON message", async () => {
    const res = await post("{bad")
    expect(res.status).toBe(400)
    expect(res.headers.get("content-type")).toContain("application/json")
    expect((await res.json()).message).toContain("not valid JSON")
  })
  test("empty body is a 400 JSON message", async () => {
    const res = await post(undefined)
    expect(res.status).toBe(400)
    expect(typeof (await res.json()).message).toBe("string")
  })
  test("schema miss is a 400 message naming the field", async () => {
    const res = await post(JSON.stringify({ n: "x" }))
    expect(res.status).toBe(400)
    const body = await res.json()
    expect(body.message).toContain("providerID")
    expect(body.message).toContain("n")
  })
  test("valid body passes through", async () => {
    const res = await post(JSON.stringify({ providerID: "cp" }))
    expect(res.status).toBe(200)
    expect(await res.json()).toEqual({ ok: true, providerID: "cp" })
  })
})

describe("chatAbortSignal", () => {
  test("client abort fires the signal and is not reported as a timeout", () => {
    const client = new AbortController()
    const abort = chatAbortSignal(60_000, client.signal)
    expect(abort.signal.aborted).toBe(false)
    client.abort()
    expect(abort.signal.aborted).toBe(true)
    expect(abort.clientAborted()).toBe(true)
    expect(abort.timedOut()).toBe(false)
  })
  test("timeout fires the signal and is reported as a timeout", async () => {
    const abort = chatAbortSignal(20, new AbortController().signal)
    await new Promise((r) => setTimeout(r, 60))
    expect(abort.signal.aborted).toBe(true)
    expect(abort.timedOut()).toBe(true)
    expect(abort.clientAborted()).toBe(false)
  })
})
