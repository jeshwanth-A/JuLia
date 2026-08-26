export default function RootLoading() {
  return (
    <main className="flex min-h-screen items-center justify-center app-bg p-4">
      <div className="route-card route-stack" aria-busy="true" aria-live="polite">
        <div className="route-skeleton route-skeleton--title" />
        <div className="route-skeleton route-skeleton--text" />
        <div className="route-skeleton route-skeleton--button" />
      </div>
    </main>
  );
}
