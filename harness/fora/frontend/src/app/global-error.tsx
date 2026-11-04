"use client";

interface GlobalErrorProps {
  error: Error & { digest?: string };
  reset: () => void;
}

export default function GlobalError({ error, reset }: GlobalErrorProps) {
  return (
    <html lang="en">
      <body className="app-bg flex min-h-screen items-center justify-center p-4">
        <div className="route-card misc3-global-error w-full max-w-lg">
          <h1 className="route-card-title">Application failed to render</h1>
          <p className="route-error">Unexpected global error.</p>
          {error.digest ? <p className="route-empty">Reference: {error.digest}</p> : null}
          <button
            className="route-btn route-btn--secondary"
            onClick={() => reset()}
            type="button"
          >
            Reload
          </button>
        </div>
      </body>
    </html>
  );
}
