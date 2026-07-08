const backendPort = process.env.NEXT_PUBLIC_BACKEND_PORT || "8000";
const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL || `http://127.0.0.1:${backendPort}`;

export default function Home() {
  return (
    <main className="workspace">
      <section className="workspacePanel" aria-labelledby="workspace-title">
        <div className="statusDot" aria-hidden="true" />
        <p className="label">Local runtime</p>
        <h1 id="workspace-title">Your App Workspace Loaded Successfully</h1>
        <p className="summary">
          Electron started the local FastAPI service, resolved loopback ports, and mounted this
          Next.js workspace.
        </p>
        <dl className="portGrid" aria-label="Runtime ports">
          <div>
            <dt>Backend port</dt>
            <dd>{backendPort}</dd>
          </div>
          <div>
            <dt>API base URL</dt>
            <dd>{apiBaseUrl}</dd>
          </div>
        </dl>
      </section>
    </main>
  );
}

