# Codex Nightly Release Gate Provider Beta

- Run date: `2026-05-05`
- Task: `codex/nightly-release-gate-provider-beta`
- Current status: closer to green, but not green

## Summary Of Changes

- Fixed provider smoke candidate ordering so connected providers are interleaved instead of exhausting all OpenAI-preferred candidates first.
- Moved Groq's working `llama-3.3-70b-versatile` ahead of the empty-response `openai/gpt-oss-120b` candidate.
- Preserved strict explicit provider/model pinning: requested provider/model tokens still do not silently fall through to another provider.
- Added regression coverage that generic OpenAI OAuth `400 Bad Request` does not trigger the narrow unsupported-model Codex fallback.
- Improved Ruff report clarity: the gate now reports issue count, affected file count, touched target count, and a dirty-tree scoped note instead of a vague command failure.
- Made frontend health probing check later candidate ports before returning failure, and downgrade the "one stale frontend port, other candidates not running" case to `WARN`.
- Made the Playwright workspace smoke deterministic by running it with `CI=1`, so it starts fresh test servers instead of reusing stale local servers.
- Updated the workspace E2E smoke for the current Files/Programs/IRB surface.
- Synced `GLANCE.md` with the new release-gate behavior and current blocker.

## Commands Run

| Command | Result |
| --- | --- |
| `python dev/scripts/verify.py --only-forge-beta-release-gate` | Initial repro failed: scoped Ruff, workspace browser smoke, and provider respond smoke. |
| `python -m pytest dev/tests/test_forge_beta_release_gate.py dev/tests/test_provider_registry.py -q` | PASS, final run `42 passed, 1 warning`. |
| `python -m py_compile dev/scripts/forge_beta_release_gate.py dev/tests/test_forge_beta_release_gate.py dev/tests/test_provider_registry.py` | PASS. |
| `python -m ruff check dev/scripts/forge_beta_release_gate.py dev/tests/test_forge_beta_release_gate.py dev/tests/test_provider_registry.py` | PASS. |
| `npm run typecheck` in `dev/frontend` | PASS through the final official gate. |
| `npm run e2e -- workspace.spec.ts` in `dev/frontend` | PASS, `3 passed`. |
| `python dev/scripts/verify.py --only-forge-beta-release-gate` | FINAL FAIL only because scoped Ruff still reports `1354` issues across `16` files in `130` touched Python targets. |
| Browser Use `node_repl` bootstrap with `iab` backend | BLOCKED: `No Codex IAB backends were discovered`. |
| `python dev/scripts/dev.py api` and `python dev/scripts/dev.py web` | Started documented local API/web servers for browser fallback verification, then stopped them. |
| `npx --yes --package @playwright/cli playwright-cli -s=forge-nightly open http://127.0.0.1:3000/workspace` | PASS: page title `Workspace \| Forge`. |
| Playwright CLI snapshot/click Models/console/requests | PASS: `/workspace` rendered, Models rail rendered provider runtime, no console warnings/errors, no captured network 4xx/5xx. |

## Provider Smoke Outcome

Final gate provider smoke passed:

```text
PASS provider respond smoke: groq/llama-3.3-70b-versatile returned non-empty text after 2 attempts
```

OpenAI still returns `400 Bad Request` for the preferred candidates in this local credential/profile state, but that no longer falsely fails the entire provider smoke when another connected provider/model can answer. Explicit requested provider/model tokens remain strict.

## Current Release-Gate Status

`extra/reports/forge-beta-release-gate-latest.md` now reports:

- `PASS` secret diff scan.
- `SKIP` frontend/backend health when those local services are not already running.
- `PASS` engine health.
- `PASS` frontend typecheck.
- `PASS` focused workspace frontend tests.
- `PASS` focused backend workspace/provider/runtime tests.
- `FAIL` scoped Ruff.
- `PASS` workspace browser smoke.
- `PASS` provider respond smoke.

The gate remains red honestly because Ruff is still a beta blocker.

## Remaining Blockers

- Scoped Ruff reports `1354` issues across `16` files in the current dirty Python target set.
- The reported Ruff files are dirty-tree baseline files such as `agents/runtime/agent_manager_support.py`, `dev/backend/services/persistence_service.py`, multiple `dev/backend/services/stores/*` files, and `system/storage/context_store_core.py`.
- This pass did not mass-format, blanket-ignore Ruff, delete tests, or claim the tree is clean.

## Browser Verification

- Browser Use IAB was attempted first and was not attachable in this Codex session.
- Playwright CLI fallback verified the live documented dev stack:
  - `http://127.0.0.1:3000/workspace` loaded with title `Workspace | Forge`.
  - The Models tab rendered `Provider & Model Runtime`.
  - Runtime status showed `Runtime Online`.
  - Saved provider connections for OpenAI and Google were visible.
  - Provider/runtime calls such as `/api/runtime/opencode/provider` and `/api/runtime/opencode/provider/auth` returned `200`.
  - Console warning/error filter returned zero messages.
  - Captured network requests had no 4xx/5xx; a few unscoped initial requests were `net::ERR_ABORTED` during project-scoped refresh and were superseded by successful scoped `200` requests.

## Files Changed

- `dev/scripts/forge_beta_release_gate.py`
- `dev/tests/test_forge_beta_release_gate.py`
- `dev/tests/test_provider_registry.py`
- `dev/frontend/e2e/workspace.spec.ts`
- `extra/reports/forge-beta-release-gate-latest.md`
- `extra/reports/codex-nightly-release-gate-provider-beta.md`
- `GLANCE.md`

Playwright CLI also refreshed transient files under `dev/frontend/.playwright-cli/`; those were not cleaned because they were in an existing untracked artifact directory and local deletion needs an explicit action-time confirmation.

## Risks And Rollback Notes

- Risk: provider smoke now passes through Groq when OpenAI candidate requests fail, so OpenAI-specific breakage is visible in attempt history but no longer the final gate blocker when another connected provider works.
- Risk: the frontend health probe now warns on a single stale candidate port plus skipped alternatives; if every running candidate returns an HTTP error, it still fails.
- Risk: the Playwright smoke uses `CI=1` to avoid stale server reuse. If port `3100` or `4100` is genuinely occupied, the smoke should now fail deterministically instead of silently reusing the wrong server.
- Rollback: revert the release-gate script and its focused tests to restore prior candidate ordering, health probing, and Playwright reuse behavior.

## DONE

- Provider smoke no longer fails just because OpenAI preferred candidates return generic `400`.
- Strict provider/model pinning and narrow unsupported-model fallback remain covered.
- Ruff failures are reported as dirty-tree scoped with counts and file preview.
- Workspace browser smoke is deterministic and green in the final official gate run.
- Required nightly report and `GLANCE.md` sync are complete.

## VERIFIED

- Focused Python tests: `42 passed, 1 warning`.
- Changed Python `py_compile`: pass.
- Changed Python Ruff: pass.
- Frontend typecheck: pass in final official gate.
- Direct workspace E2E: `3 passed`.
- Final official beta gate: failed only on scoped Ruff.
- Live localhost Playwright CLI fallback: `/workspace` and Models/provider runtime render with zero console warnings/errors.

## REMAINING

- Fix or baseline the inherited scoped Ruff errors without blanket ignores or mass-formatting.
- Re-run `python dev/scripts/verify.py --only-forge-beta-release-gate` after Ruff cleanup.

## RECOMMENDED NEXT TASK

Run a narrow Ruff-baseline cleanup pass over the `16` reported files, starting with undefined-import/type-name errors in `system/storage/context_store_core.py` and the store modules.
