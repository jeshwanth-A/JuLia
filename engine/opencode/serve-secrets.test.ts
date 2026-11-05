import { expect, test } from "bun:test"
import fs from "fs"
import os from "os"
import path from "path"
import {
  CLIPROXY_ENV,
  GROK_ENV,
  TOKENHARBOR_ENV,
  cliproxyKeyFromConfigYaml,
  grokAuthJsonPath,
  grokTokenFromAuthJson,
  loadEngineSecrets,
} from "./serve-secrets"
import * as secrets from "./serve-secrets"

const files = (map: Record<string, string>) => (file: string) => map[file]

test("grok token is the first non-empty key in auth.json", () => {
  expect(grokTokenFromAuthJson(JSON.stringify({ a: { key: "" }, b: { key: " tok " } }))).toBe("tok")
  expect(grokTokenFromAuthJson("not json")).toBe("")
  expect(grokTokenFromAuthJson(undefined)).toBe("")
})

test("grok auth path honours overrides, else ~/.grok", () => {
  expect(grokAuthJsonPath({ GROK_BUILD_AUTH_JSON: "/x/a.json" }, "/h")).toBe("/x/a.json")
  expect(grokAuthJsonPath({ GROK_HOME: "/g" }, "/h")).toBe("/g/auth.json")
  expect(grokAuthJsonPath({}, "/h")).toBe("/h/.grok/auth.json")
})

test("cliproxy key comes from a top-level api-keys list only", () => {
  expect(cliproxyKeyFromConfigYaml('port: 1\napi-keys:\n  - "k-1"\n  - "k-2"\nx: 1\n')).toBe("k-1")
  expect(cliproxyKeyFromConfigYaml('port: 1\nopenai:\n  - api-key: "nope"\n')).toBe("")
})

test("env names are filled from their files, never overwritten, and status shows no values", () => {
  const env: Record<string, string | undefined> = {}
  const read = files({
    "/h/.grok/auth.json": JSON.stringify({ s: { key: "grok-secret-value" } }),
    "/mnt/data/.cli-proxy-api/tokenharbor.env": "export TOKENHARBOR_API_KEY='th-secret-value'\n",
  })
  const status = loadEngineSecrets(env, read, "/h")
  expect(status).toEqual({ [TOKENHARBOR_ENV]: "set", [GROK_ENV]: "set", [CLIPROXY_ENV]: "set" })
  expect(env[GROK_ENV]).toBe("grok-secret-value")
  expect(env[TOKENHARBOR_ENV]).toBe("th-secret-value")
  expect(env[CLIPROXY_ENV]).toBe("sk-dummy")
  expect(JSON.stringify(status)).not.toContain("secret-value")

  const already: Record<string, string | undefined> = { [GROK_ENV]: "from-env" }
  loadEngineSecrets(already, read, "/h")
  expect(already[GROK_ENV]).toBe("from-env")
})

test("a missing grok session reports missing, not an empty string set", () => {
  const env: Record<string, string | undefined> = {}
  const status = loadEngineSecrets(env, () => undefined, "/h")
  expect(status[GROK_ENV]).toBe("missing")
  expect(GROK_ENV in env).toBe(false)
})

// Grok session tokens expire after ~6 h; the engine must pick up a re-login without a restart.
function grokFixture(token: string) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "grok-auth-"))
  const file = path.join(dir, "auth.json")
  const write = (key: string) => fs.writeFileSync(file, JSON.stringify({ session: { key } }))
  write(token)
  const env: Record<string, string | undefined> = { GROK_BUILD_AUTH_JSON: file }
  loadEngineSecrets(env, undefined, dir)
  return { dir, write, env }
}

// Fake upstream: accepts only `valid`, records the bearer of every call. No network.
function fakeUpstream(valid: () => string) {
  const calls: string[] = []
  const fetchFn = async (_url: any, init?: any) => {
    const bearer = new Headers(init?.headers).get("authorization") || ""
    calls.push(bearer.replace(/^Bearer /, ""))
    return new Response("{}", { status: bearer === `Bearer ${valid()}` ? 200 : 401 })
  }
  return { calls, fetchFn }
}

const call = (fetchFn: (u: any, i?: any) => Promise<Response>, token: string) =>
  fetchFn("https://upstream.invalid/v1/chat", { method: "POST", headers: { Authorization: `Bearer ${token}` }, body: "{}" })

test("a 401 re-reads auth.json and retries once with the new grok token", async () => {
  const { dir, write, env } = grokFixture("tok-old")
  try {
    expect(env[GROK_ENV]).toBe("tok-old")
    let valid = "tok-old"
    const up = fakeUpstream(() => valid)
    const guarded = secrets.withGrokTokenRefresh(up.fetchFn, env, undefined, dir)

    expect((await call(guarded, "tok-old")).status).toBe(200)

    valid = "tok-new" // token expired upstream; user logged in again, auth.json now holds the new one
    write("tok-new")
    const res = await call(guarded, "tok-old")
    expect(res.status).toBe(200)
    expect(env[GROK_ENV]).toBe("tok-new")
    expect(up.calls).toEqual(["tok-old", "tok-old", "tok-new"])

    // The SDK still holds the stale key: later calls go out with the new token straight away.
    up.calls.length = 0
    expect((await call(guarded, "tok-old")).status).toBe(200)
    expect(up.calls).toEqual(["tok-new"])
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

test("401 refresh never loops: unchanged file or still-401 gives up after one retry", async () => {
  const { dir, write, env } = grokFixture("tok-old")
  try {
    const up = fakeUpstream(() => "never")
    const guarded = secrets.withGrokTokenRefresh(up.fetchFn, env, undefined, dir)

    expect((await call(guarded, "tok-old")).status).toBe(401)
    expect(up.calls).toEqual(["tok-old"]) // file unchanged: no retry

    up.calls.length = 0
    write("tok-new") // changed, but upstream still rejects it
    expect((await call(guarded, "tok-old")).status).toBe(401)
    expect(up.calls).toEqual(["tok-old", "tok-new"]) // exactly one retry
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

test("401 refresh leaves other providers' keys alone", async () => {
  const { dir, write, env } = grokFixture("tok-old")
  try {
    const up = fakeUpstream(() => "other-valid")
    const guarded = secrets.withGrokTokenRefresh(up.fetchFn, env, undefined, dir)
    write("tok-new")
    expect((await call(guarded, "some-other-key")).status).toBe(401)
    expect(up.calls).toEqual(["some-other-key"])
    expect(env[GROK_ENV]).toBe("tok-old")
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})
