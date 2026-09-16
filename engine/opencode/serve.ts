import fs from "fs"
import { Server } from "./src/server/server"

function loadFallbackSecrets() {
  if (!process.env.TOKENHARBOR_API_KEY?.trim()) {
    const envFile = "/mnt/data/.cli-proxy-api/tokenharbor.env"
    try {
      if (fs.existsSync(envFile)) {
        const lines = fs.readFileSync(envFile, "utf-8").split("\n")
        for (const line of lines) {
          const trimmed = line.trim().replace(/^export\s+/, "")
          if (trimmed.startsWith("TOKENHARBOR_API_KEY=")) {
            const val = trimmed.slice("TOKENHARBOR_API_KEY=".length).trim().replace(/^['"]|['"]$/g, "")
            if (val) {
              process.env.TOKENHARBOR_API_KEY = val
              Bun.env.TOKENHARBOR_API_KEY = val
              break
            }
          }
        }
      }
    } catch {}
  }
}

loadFallbackSecrets()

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
