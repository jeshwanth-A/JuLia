export namespace Env {
  export function all(): Record<string, string> {
    const merged: Record<string, string> = {}
    const processEnv = globalThis.process?.env ?? {}
    for (const [key, value] of Object.entries(processEnv)) {
      if (typeof value !== "string") continue
      const normalizedKey = String(key || "").trim()
      const normalizedValue = value.trim()
      if (!normalizedKey || !normalizedValue) continue
      merged[normalizedKey] = normalizedValue
    }
    for (const [key, value] of Object.entries(Bun.env)) {
      if (typeof value !== "string") continue
      const normalizedKey = String(key || "").trim()
      const normalizedValue = value.trim()
      if (!normalizedKey || !normalizedValue) continue
      merged[normalizedKey] = normalizedValue
    }
    return merged
  }

  export function get(key: string): string | undefined {
    const token = String(key || "").trim()
    if (!token) {
      return undefined
    }
    const bunValue = Bun.env[token]
    if (typeof bunValue === "string") {
      const normalized = bunValue.trim()
      if (normalized) {
        return normalized
      }
    }
    const processValue = globalThis.process?.env?.[token]
    if (typeof processValue === "string") {
      const normalized = processValue.trim()
      if (normalized) {
        return normalized
      }
    }
    return undefined
  }
}
