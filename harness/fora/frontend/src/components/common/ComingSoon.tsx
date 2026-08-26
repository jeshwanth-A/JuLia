export function ComingSoon({ title = "Coming soon" }: { title?: string }) {
  return (
    <div className="route-shell app-bg">
      <section className="route-content" style={{ display: "flex", alignItems: "center", justifyContent: "center", minHeight: "100vh" }}>
        <article className="route-card" style={{ maxWidth: 400, textAlign: "center" }}>
          <h1 className="route-card-title">{title}</h1>
          <p className="route-empty" style={{ marginTop: "0.5rem" }}>
            This area is disabled for the current Forge public beta. Check back later when monetization and store features are active.
          </p>
        </article>
      </section>
    </div>
  );
}
