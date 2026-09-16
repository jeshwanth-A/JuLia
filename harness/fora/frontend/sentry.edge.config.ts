import * as Sentry from "@sentry/nextjs";

Sentry.init({
  dsn: process.env.NEXT_PUBLIC_SENTRY_DSN || "https://82eec6f0c2596109f760adfd2761f2c3@o4512094888198144.ingest.us.sentry.io/4512094963564544",
  tracesSampleRate: 1.0,
  debug: false,
});
