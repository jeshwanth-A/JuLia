// Where the engine listens. Loopback by default: the OpenCode server exposes
// shell and file routes, so it must not be reachable from the LAN unless the
// operator opts in with JULIA_OPENCODE_BIND_HOST (e.g. 0.0.0.0 in a container).
// Not JULIA_OPENCODE_HOST: that one is the address Fora/Forge use to *reach*
// the engine (it may be a docker service name like "engine").
export const DEFAULT_BIND_HOST = "127.0.0.1"

export function resolveBindHost(env: Record<string, string | undefined>): string {
  return env.JULIA_OPENCODE_BIND_HOST?.trim() || DEFAULT_BIND_HOST
}

export function isLoopbackHost(host: string): boolean {
  return host === "localhost" || host === "::1" || host === "[::1]" || /^127\./.test(host)
}

// Address to probe for "is an engine already running" (0.0.0.0 is not dialable).
export function healthProbeHost(bindHost: string): string {
  return bindHost === "0.0.0.0" || bindHost === "::" || bindHost === "[::]" ? "127.0.0.1" : bindHost
}
