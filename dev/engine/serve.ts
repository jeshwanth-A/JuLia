import { Server } from "./src/server/server"

const server = Server.listen({
  port: 4096,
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
