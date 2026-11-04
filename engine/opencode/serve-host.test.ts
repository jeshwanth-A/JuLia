import { expect, test } from "bun:test"
import { healthProbeHost, isLoopbackHost, resolveBindHost } from "./serve-host"

test("binds loopback unless explicitly overridden", () => {
  expect(resolveBindHost({})).toBe("127.0.0.1")
  expect(resolveBindHost({ JULIA_OPENCODE_BIND_HOST: "  " })).toBe("127.0.0.1")
  expect(resolveBindHost({ JULIA_OPENCODE_HOST: "engine" })).toBe("127.0.0.1")
  expect(resolveBindHost({ JULIA_OPENCODE_BIND_HOST: "0.0.0.0" })).toBe("0.0.0.0")
})

test("loopback detection and probe host", () => {
  expect(isLoopbackHost("127.0.0.1")).toBe(true)
  expect(isLoopbackHost("0.0.0.0")).toBe(false)
  expect(healthProbeHost("0.0.0.0")).toBe("127.0.0.1")
  expect(healthProbeHost("192.168.1.5")).toBe("192.168.1.5")
})
