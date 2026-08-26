import { Server } from "./src/server/server"

const DEFAULT_PORT = 4096

function resolvePort() {
  const raw = Bun.env.JULIA_OPENCODE_PORT?.trim() ?? ""
  const parsed = Number.parseInt(raw, 10)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : DEFAULT_PORT
}

async function hasHealthyRuntime(port: number) {
  try {
    const response = await fetch(`http://127.0.0.1:${port}/global/health`)
    return response.ok
  } catch {
    return false
  }
}

const port = resolvePort()

if (await hasHealthyRuntime(port)) {
  console.log(`opencode server already listening on http://127.0.0.1:${port}`)
  process.exit(0)
}

const server = Server.listen({
  port,
  hostname: "0.0.0.0",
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
