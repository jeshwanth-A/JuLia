export default function RootLoading() {
  return (
    <main className="flex min-h-screen items-center justify-center app-bg p-4">
      <div className="route-page-loading" aria-busy="true" aria-live="polite">
        <div className="route-card route-stack" style={{ width: "min(360px, 100%)" }}>
          <div className="route-skeleton route-skeleton--title" />
          <div className="route-skeleton route-skeleton--text" />
          <div className="route-skeleton route-skeleton--button" />
        </div>
        <p className="route-page-loading__text">Loading...</p>
      </div>
    </main>
  );
}
