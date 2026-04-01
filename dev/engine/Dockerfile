FROM oven/bun:1.2.23 AS deps

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 make g++ \
    && rm -rf /var/lib/apt/lists/*

COPY dev/engine/package.json dev/engine/bun.lock ./
RUN bun install --frozen-lockfile


FROM oven/bun:1.2.23

WORKDIR /app

COPY --from=deps /app/node_modules ./node_modules
COPY dev/engine ./

EXPOSE 4096

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD bun -e "const response = await fetch('http://127.0.0.1:4096/global/health'); process.exit(response.ok ? 0 : 1)"

CMD ["bun", "run", "serve.ts"]
