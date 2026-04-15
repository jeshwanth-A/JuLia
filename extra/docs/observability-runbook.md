# Forge Observability Runbook

Forge now ships a production observability baseline across the API and deploy stack:

- request correlation with `X-Request-ID`
- structured JSON logs from the backend
- centralized log collection with `promtail -> loki`
- Prometheus metrics at `/metrics`
- readiness and health signals at `/ready`, `/api/health`, and `/health`
- optional Sentry error tracking via `JULIA_SENTRY_DSN`
- provisioned Grafana dashboards and Prometheus alerts

## Health Signals

- `GET /health`
  Purpose: liveness only. If this fails, the process is not healthy enough to answer probes.
- `GET /ready`
  Purpose: readiness for production traffic. Returns `503` when a critical dependency is down.
- `GET /api/health`
  Purpose: detailed service health payload with dependency and SLO metadata.
- `GET /metrics`
  Purpose: Prometheus scrape endpoint. Internal-only in the production topology.

Critical readiness dependencies:

- Supabase-backed persistence
- auth guardrails in production
- SMTP configuration for public auth flows
- embedded engine reachability
- local runtime disk free space above `JULIA_DISK_FREE_MIN_BYTES`

## Default SLO Targets

- Availability: `99.9%`
- p95 latency: `750ms`
- 5xx error ratio: `< 1%`

Alert thresholds are intentionally looser than the SLO target so operators get warned before the full budget is gone:

- API down for `2m`
- 5xx ratio above `2%` for `10m`
- p95 latency above `750ms` for `15m`
- critical dependency unhealthy for `5m`

## Production Stack

The deploy path enables the `observability` compose profile when `FORGE_ENABLE_OBSERVABILITY_STACK=1`.

Services:

- `prometheus`
- `loki`
- `promtail`
- `grafana`
- `alertmanager`

Provisioned files live under:

- `dev/deploy/observability/prometheus.yml`
- `dev/deploy/observability/alerts.yml`
- `dev/deploy/observability/loki-config.yml`
- `dev/deploy/observability/promtail.yml`
- `dev/deploy/observability/grafana/`

## Operator Access

Grafana is bound to localhost on the server, not the public edge:

```powershell
ssh -i $KEY $HOST "-L 3001:127.0.0.1:3001"
```

Then open:

- `http://127.0.0.1:3001`

Use the credentials in `/srv/forge/config/.env.production`:

- `OBSERVABILITY_GRAFANA_ADMIN_USER`
- `OBSERVABILITY_GRAFANA_ADMIN_PASSWORD`

## Alert Delivery

Set `OBSERVABILITY_ALERT_WEBHOOK_URL` in the production env file to forward Alertmanager notifications to a paging or chat endpoint.

Without that webhook, alerts still evaluate in Prometheus and appear in Grafana, but they are not forwarded off-box.

## Log Correlation

Every backend response now returns `X-Request-ID`. Error payloads also include `request_id`.

Use that value in Loki queries, for example:

```text
{compose_project="forge-beta",service="api"} |= "req_1234abcd"
```

## Smoke Verification

`dev/deploy/smoke-check.sh` now verifies:

- public `/health`
- public `/ready`
- public `/api/health`
- internal `/metrics`
- Grafana health when the observability profile is enabled
