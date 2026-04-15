FROM node:20-bookworm-slim AS deps

WORKDIR /app

COPY dev/frontend/package.json dev/frontend/package-lock.json ./
RUN npm ci


FROM node:20-bookworm-slim AS build

WORKDIR /app

ARG NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ARG NEXT_PUBLIC_WS_URL=ws://localhost:8000
ARG NEXT_PUBLIC_OPENCODE_URL=http://localhost:4096
ARG NEXT_PUBLIC_SITE_URL=http://localhost:3000
ARG NEXT_PUBLIC_JULIA_DEV_MODE=true

ENV NEXT_PUBLIC_API_BASE_URL=${NEXT_PUBLIC_API_BASE_URL} \
    NEXT_PUBLIC_API_URL=${NEXT_PUBLIC_API_URL} \
    NEXT_PUBLIC_WS_URL=${NEXT_PUBLIC_WS_URL} \
    NEXT_PUBLIC_OPENCODE_URL=${NEXT_PUBLIC_OPENCODE_URL} \
    NEXT_PUBLIC_SITE_URL=${NEXT_PUBLIC_SITE_URL} \
    NEXT_PUBLIC_JULIA_DEV_MODE=${NEXT_PUBLIC_JULIA_DEV_MODE}

COPY --from=deps /app/node_modules ./node_modules
COPY dev/frontend ./
COPY dev/engine/sdk /engine/sdk

RUN npm run build


FROM node:20-bookworm-slim AS runtime-deps

WORKDIR /app

COPY dev/frontend/package.json dev/frontend/package-lock.json ./
RUN npm ci --omit=dev \
    && npm install --no-save typescript \
    && npm cache clean --force


FROM node:20-bookworm-slim

WORKDIR /app

ENV NODE_ENV=production \
    HOSTNAME=0.0.0.0 \
    PORT=3000 \
    NEXT_TELEMETRY_DISABLED=1 \
    HOME=/tmp

RUN groupadd --system --gid 10001 julia \
    && useradd --system --uid 10001 --gid julia --home-dir /home/julia --create-home --shell /usr/sbin/nologin julia

COPY --from=runtime-deps --chown=julia:julia /app/node_modules ./node_modules
COPY --from=build --chown=julia:julia /app/.next ./.next
COPY --from=build --chown=julia:julia /app/package.json ./package.json
COPY --from=build --chown=julia:julia /app/next.config.ts ./next.config.ts

RUN rm -rf /app/.next/cache \
    && ln -s /tmp/next-cache /app/.next/cache

USER julia

EXPOSE 3000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD node -e "fetch('http://127.0.0.1:3000').then((response) => process.exit(response.ok ? 0 : 1)).catch(() => process.exit(1))"

CMD ["node", "./node_modules/next/dist/bin/next", "start", "--hostname", "0.0.0.0", "--port", "3000"]
