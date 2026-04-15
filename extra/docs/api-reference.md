# JuLia API Reference

Source of truth: FastAPI OpenAPI schema generated into:
- `dev/frontend/src/lib/generated/openapi.json`
- `dev/frontend/src/lib/generated/contracts.ts`

Regenerate after API changes:

```bash
cd JuLia
python scripts/export_openapi.py
```

## Authentication and transport

- Most `/api/*` routes require an authenticated session.
- Auth can be provided by `Authorization: Bearer <token>` header or auth cookies.
- WebSocket endpoint: `/ws/agent`.

## REST endpoints

### Agent routes

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/agent/query` | Run agent query with optional context persistence |
| `POST` | `/api/agent/tool` | Execute a single tool directly |
| `POST` | `/api/agent/reset` | Reset agent state |
| `GET` | `/api/agent/budget` | Get current budget snapshot |

### Auth routes

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/auth/login` | Email/password login |
| `POST` | `/api/auth/signup` | Create account |
| `POST` | `/api/auth/oauth/{provider}` | OAuth sign-in flow |
| `GET` | `/api/auth/me` | Resolve current session user |
| `POST` | `/api/auth/refresh` | Refresh tokens/session |
| `POST` | `/api/auth/logout` | Revoke session |
| `POST` | `/api/auth/forgot-password` | Request password reset |
| `POST` | `/api/auth/reset-password` | Complete password reset |

### Model routes

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/models` | List available models |
| `GET` | `/api/models/{model_id}` | Read model metadata and parameters |
| `GET` | `/api/models/{model_id}/mesh` | Get current mesh payload |
| `PATCH` | `/api/models/{model_id}/params` | Patch model parameters |
| `POST` | `/api/models/{model_id}/export` | Start model export |
| `GET` | `/api/models/{model_id}/exports/{file_name}` | Download export artifact |
| `GET` | `/api/models/{model_id}/snapshot` | Retrieve model snapshot payload |

### Package routes

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/packages` | List installed packages |
| `GET` | `/api/packages/marketplace` | List marketplace items (installed + available) |
| `POST` | `/api/packages/upload` | Upload/publish package metadata |
| `GET` | `/api/packages/{plugin_id}` | Get package details |
| `POST` | `/api/packages/{plugin_id}/install` | Install package from available bundle |
| `POST` | `/api/packages/{plugin_id}/uninstall` | Uninstall package (if removable) |
| `POST` | `/api/packages/{plugin_id}/enable` | Enable package and attempt load |
| `POST` | `/api/packages/{plugin_id}/disable` | Disable package and unload |
| `POST` | `/api/packages/{plugin_id}/rollback` | Roll back to snapshot |
| `POST` | `/api/packages/preset/{preset_id}/apply` | Apply preset overrides |

Legacy `/api/plugins/*` endpoints remain available as deprecated aliases.

### Compute routes

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/compute/providers` | Provider availability/status |
| `POST` | `/api/compute/tests/run` | Run predefined test immediately |
| `POST` | `/api/compute/tests/custom` | Run custom test payload immediately |
| `POST` | `/api/compute/tests/jobs` | Queue predefined test job |
| `POST` | `/api/compute/tests/custom/jobs` | Queue custom test job |
| `GET` | `/api/compute/jobs` | List active/recent jobs |
| `GET` | `/api/compute/jobs/history` | List historical jobs |
| `GET` | `/api/compute/jobs/{job_id}` | Get single job status |
| `POST` | `/api/compute/jobs/{job_id}/cancel` | Cancel job |
| `POST` | `/api/compute/jobs/{job_id}/retry` | Retry job |

### Billing routes

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/billing/subscription` | Read active subscription |
| `POST` | `/api/billing/subscription` | Start subscription |
| `DELETE` | `/api/billing/subscription` | Cancel subscription |
| `POST` | `/api/billing/packages/{plugin_id}/checkout` | Start package checkout session |

### Project routes

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/projects` | List projects |
| `POST` | `/api/projects` | Create project |
| `GET` | `/api/projects/{project_id}` | Get project |
| `PATCH` | `/api/projects/{project_id}` | Update project |
| `DELETE` | `/api/projects/{project_id}` | Delete project |
| `POST` | `/api/projects/{project_id}/duplicate` | Duplicate project |
| `POST` | `/api/projects/{project_id}/archive` | Archive project |
| `POST` | `/api/projects/{project_id}/save` | Persist runtime state to project |
| `POST` | `/api/projects/{project_id}/load` | Load project into runtime |
| `GET` | `/api/projects/{project_id}/conversations` | List conversations |
| `POST` | `/api/projects/{project_id}/conversations` | Create conversation |
| `PATCH` | `/api/projects/{project_id}/conversations/{conversation_id}` | Append conversation messages |
| `POST` | `/api/projects/{project_id}/export` | Export project bundle |
| `GET` | `/api/projects/exports/{file_name}` | Download project export |

### Settings routes

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/settings` | Read merged settings |
| `PATCH` | `/api/settings` | Patch settings keys |
| `GET` | `/api/settings/schema` | Read merged settings schema |
| `POST` | `/api/settings/reset` | Reset settings |

### Runtime backbone routes

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/runtime/capability-matrix` | Read the current `capability_matrix_v1` payload |
| `GET` | `/api/runtime/confirmation-policy` | Read the current `confirmation_policy_v1` payload |
| `GET` | `/api/runtime/action-logs` | List `action_log_v1` records |
| `GET` | `/api/runtime/action-logs/{action_id}` | Read a single `action_log_v1` record |
| `GET` | `/api/runtime/work-items` | List `work_item_record_v1` records |
| `GET` | `/api/runtime/work-items/{work_item_id}` | Read a single `work_item_record_v1` record |
| `GET` | `/api/runtime/visions` | List `vision_record_v1` records |
| `GET` | `/api/runtime/visions/{vision_id}` | Read a single `vision_record_v1` record |

### Test routes

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/tests` | List tests |
| `POST` | `/api/tests/run` | Run predefined test |
| `POST` | `/api/tests/custom` | Run custom test |
| `GET` | `/api/tests/results` | List test results |

### Health routes

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Liveness probe |
| `GET` | `/ready` | Readiness probe with dependency checks |
| `GET` | `/api/health` | Detailed API health payload with SLO metadata |
| `GET` | `/metrics` | Prometheus metrics export |

## WebSocket protocol (`/ws/agent`)

### Protocol negotiation

- Supported protocol versions: `1.0`, `1.1`
- Default protocol version: `1.1`
- Client may pass:
  - query param: `?protocol=1.1`
  - header: `x-julia-ws-protocol: 1.1`

### Authentication

The endpoint accepts auth from:
- `Authorization` header
- query token (`token` or `access_token`)
- `julia_access_token` cookie

### Inbound client messages

| `type` | Required payload | Result |
| --- | --- | --- |
| `ping` | `timestamp` (optional) | Server replies with `pong` |
| `reset` | none | Resets agent state and returns status + response |
| `query` | `text` (required), `context` (optional object) | Runs full agent query pipeline |

Unsupported `type` values return an `error` event.

### Outbound server events

| `type` | Payload keys | Meaning |
| --- | --- | --- |
| `pong` | `timestamp` | Ping acknowledgement |
| `status` | `text` | Status progress update |
| `step` | `step` | Intermediate reasoning/tool step |
| `mesh_update` | `mesh` | Updated mesh payload |
| `response` | `output` | Final agent output |
| `error` | `message` | Validation or runtime error |

### Close codes

- `4400`: unsupported protocol
- `4401`: unauthorized (outside dev fallback mode)

## Error envelope

Standard HTTP exceptions return:

```json
{
  "detail": "Error detail",
  "error": {
    "code": "http_400",
    "message": "Error detail",
    "retryable": false
  }
}
```

