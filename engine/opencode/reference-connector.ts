type ConnectorReadyFrame = {
  protocol: string
  type: "ready"
  connector_id: string
  manifest_endpoint: string
  invoke_endpoint: string
}

type ConnectorResultFrame = {
  protocol: string
  type: "result"
  request_id?: string
  operation: string
  result: Record<string, unknown>
}

type ConnectorErrorFrame = {
  protocol: string
  type: "error"
  request_id?: string
  operation?: string
  error: {
    code: string
    message: string
    retryable: boolean
  }
}

type ConnectorManifest = {
  connector_id: string
  operation_count: number
  protocol: {
    name: string
    websocket_endpoint: string
    manifest_endpoint: string
  }
}

const protocolId = "julia.external.v1"
const baseUrl = process.env.JULIA_BASE_URL ?? "http://127.0.0.1:8000"
const token = process.env.JULIA_TOKEN ?? ""

if (!token) {
  throw new Error("Set JULIA_TOKEN to a JuLia bearer token before running this example.")
}

function getWebSocketUrl() {
  const url = new URL("/ws/connectors/external", baseUrl)
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:"
  url.searchParams.set("protocol", protocolId)
  url.searchParams.set("token", token)
  return url.toString()
}

async function fetchManifest() {
  const response = await fetch(new URL("/api/connectors/external/manifest", baseUrl), {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  })
  if (!response.ok) {
    throw new Error(`Manifest request failed: ${response.status} ${response.statusText}`)
  }
  return (await response.json()) as ConnectorManifest
}

function waitForOpen(socket: WebSocket) {
  return new Promise<void>((resolve, reject) => {
    socket.addEventListener("open", () => resolve(), { once: true })
    socket.addEventListener("error", () => reject(new Error("WebSocket connection failed")), {
      once: true,
    })
  })
}

function waitForReady(socket: WebSocket) {
  return new Promise<ConnectorReadyFrame>((resolve, reject) => {
    const onMessage = (event: MessageEvent) => {
      const message = JSON.parse(String(event.data)) as ConnectorReadyFrame | ConnectorErrorFrame
      if (message.type === "ready") {
        socket.removeEventListener("message", onMessage)
        resolve(message)
        return
      }
      if (message.type === "error") {
        socket.removeEventListener("message", onMessage)
        reject(new Error(message.error.message))
      }
    }

    socket.addEventListener("message", onMessage)
  })
}

function invokeConnector(
  socket: WebSocket,
  operation: string,
  payload: Record<string, unknown>,
) {
  return new Promise<Record<string, unknown>>((resolve, reject) => {
    const requestId = crypto.randomUUID()

    const onMessage = (event: MessageEvent) => {
      const message = JSON.parse(String(event.data)) as ConnectorResultFrame | ConnectorErrorFrame
      if (message.request_id !== requestId) {
        return
      }
      socket.removeEventListener("message", onMessage)
      if (message.type === "error") {
        reject(new Error(message.error.message))
        return
      }
      resolve(message.result)
    }

    socket.addEventListener("message", onMessage)
    socket.send(
      JSON.stringify({
        type: "invoke",
        request_id: requestId,
        operation,
        payload,
      }),
    )
  })
}

async function main() {
  const manifest = await fetchManifest()
  console.log("Connected to", manifest.connector_id)
  console.log("Operation count:", manifest.operation_count)

  const socket = new WebSocket(getWebSocketUrl())
  await waitForOpen(socket)
  const ready = await waitForReady(socket)
  console.log("Session ready via", ready.connector_id)

  const agents = await invokeConnector(socket, "agent.list", {})
  console.log("Known agents:", agents)

  const response = await invokeConnector(socket, "query.respond", {
    text: "Summarize the active JuLia agent in one sentence.",
    persist: false,
  })
  console.log("Agent response:", response)

  socket.close()
}

await main()
