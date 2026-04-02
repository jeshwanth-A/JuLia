export namespace Env {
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
