FROM oven/bun:1.2.23 AS deps

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 make g++ \
    && rm -rf /var/lib/apt/lists/*

COPY dev/engine/package.json dev/engine/bun.lock ./
RUN bun install --frozen-lockfile --production


FROM oven/bun:1.2.23

WORKDIR /app

ENV NODE_ENV=production \
    HOME=/home/julia \
    XDG_DATA_HOME=/home/julia/.local/share \
    XDG_CONFIG_HOME=/tmp/opencode-config \
    XDG_STATE_HOME=/tmp/opencode-state \
    XDG_CACHE_HOME=/tmp/opencode-cache \
    TMPDIR=/tmp

RUN groupadd --system --gid 10001 julia \
    && useradd --system --uid 10001 --gid julia --home-dir /home/julia --create-home --shell /usr/sbin/nologin julia \
    && mkdir -p /home/julia/.local/share/opencode \
    && chown -R julia:julia /app /home/julia

COPY --from=deps --chown=julia:julia /app/node_modules ./node_modules
COPY --chown=julia:julia dev/engine ./

USER julia

EXPOSE 4096

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD bun -e "const response = await fetch('http://127.0.0.1:4096/global/health'); process.exit(response.ok ? 0 : 1)"

# Containers must listen on all interfaces; the compose network is the boundary.
ENV JULIA_OPENCODE_BIND_HOST=0.0.0.0

CMD ["bun", "run", "serve.ts"]
