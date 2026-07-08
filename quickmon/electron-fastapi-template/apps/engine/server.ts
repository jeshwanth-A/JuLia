const host = process.env.QUICKMON_ENGINE_HOST || "127.0.0.1";
const port = Number(process.env.QUICKMON_ENGINE_PORT || 4096);

Bun.serve({
  hostname: host,
  port,
  fetch(request) {
    const url = new URL(request.url);
    if (url.pathname === "/health") {
      return Response.json({ status: "healthy", runtime: "bun" });
    }
    return Response.json({ name: "quickmon-template-engine", status: "ready" });
  }
});

console.log(`QuickMon Bun sidecar listening on http://${host}:${port}`);

