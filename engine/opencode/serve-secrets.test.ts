import { expect, test } from "bun:test"
import {
  CLIPROXY_ENV,
  GROK_ENV,
  TOKENHARBOR_ENV,
  cliproxyKeyFromConfigYaml,
  grokAuthJsonPath,
  grokTokenFromAuthJson,
  loadEngineSecrets,
} from "./serve-secrets"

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
