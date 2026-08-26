"use client";

interface RootErrorProps {
  error: Error & { digest?: string };
  reset: () => void;
}

export default function RootError({ error, reset }: RootErrorProps) {
  return (
    <main className="flex min-h-screen items-center justify-center app-bg p-4">
      <div className="route-card w-full max-w-lg">
        <h1 className="route-card-title">Something went wrong</h1>
        <p className="route-error">Unexpected application error.</p>
        {error.digest ? <p className="route-empty">Reference: {error.digest}</p> : null}
        <button
          className="route-btn route-btn--secondary"
          onClick={() => reset()}
          type="button"
        >
          Try again
        </button>
      </div>
    </main>
  );
}
