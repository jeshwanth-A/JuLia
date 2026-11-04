import { Server } from "./src/server/server"
import { loadEngineSecrets } from "./serve-secrets"
import { healthProbeHost, isLoopbackHost, resolveBindHost } from "./serve-host"

const secretStatus = loadEngineSecrets(process.env)
console.log(`engine secrets (names only): ${Object.entries(secretStatus).map(([name, state]) => `${name}=${state}`).join(" ")}`)

const DEFAULT_PORT = 4096

function resolvePort() {
  const raw = Bun.env.JULIA_OPENCODE_PORT?.trim() ?? ""
  const parsed = Number.parseInt(raw, 10)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : DEFAULT_PORT
}

async function hasHealthyRuntime(host: string, port: number) {
  try {
    const response = await fetch(`http://${healthProbeHost(host)}:${port}/global/health`)
    return response.ok
  } catch {
    return false
  }
}

const port = resolvePort()
const hostname = resolveBindHost(Bun.env)

if (await hasHealthyRuntime(hostname, port)) {
  console.log(`opencode server already listening on http://${healthProbeHost(hostname)}:${port}`)
  process.exit(0)
}

if (!isLoopbackHost(hostname) && !Bun.env.OPENCODE_SERVER_PASSWORD) {
  console.warn(
    `WARNING: engine bound to ${hostname} without OPENCODE_SERVER_PASSWORD; any host that can reach it can run shell commands.`,
  )
}

const server = Server.listen({
  port,
  hostname,
  cors: [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3001",
  ],
})

console.log(`opencode server listening on http://${server.hostname}:${server.port}`)

await new Promise(() => {})
await server.stop()
