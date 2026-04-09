# Forge Phase 6 Launch Gate

- Generated: `2026-04-01T16:54:32+00:00`
- Status: `passed`
- Smoke checklist: `extra\reports\forge-phase6-launch-smoke-checklist.md`
- Rollback steps: `extra\reports\forge-phase6-rollback-steps.md`

## Commands

| Step | Status | Command |
| --- | --- | --- |
| Forge phase 6 backend smoke pack | passed | `C:\Users\jeshw\AppData\Local\Programs\Python\Python310\python.exe -m pytest -q dev/tests/test_forge_phase2_backend_authority.py dev/tests/test_forge_phase6_launch_contract.py dev/tests/test_forge_phase6_launch_smoke.py dev/tests/integration/test_api_routes_integration.py` |
| Forge phase 6 frontend smoke pack | passed | `C:\Program Files\nodejs\npm.cmd run test -- src/app/account/page.test.tsx src/app/plugins/page.test.tsx src/app/auth-guardrails.test.tsx` |

## Launch Smoke Checklist

# Forge Phase 6 Launch Smoke Checklist

Date:
Deployed commit:
Operator:
Environment: `production`

## Automated gate

- [ ] `python dev/scripts/forge_phase6_launch_runner.py`
- [ ] Backend smoke pack passed.
- [ ] Frontend smoke pack passed.

## Production checks

- [ ] `https://forgefora.com` loads over HTTPS without mixed-content or certificate errors.
- [ ] Signup works with email/password.
- [ ] Login works with email/password.
- [ ] Logout revokes the current session.
- [ ] Forgot-password email flow sends successfully through the configured Supabase SMTP provider.
- [ ] Reset-password flow accepts the token from the production email and the new password works.
- [ ] `aiearngrok@gmail.com` lands as admin and receives the first member number if created first.
- [ ] Later accounts receive the next available member number in signup order.
- [ ] Username and forge-name uniqueness work without any reserved identity exceptions.
- [ ] The account card shows the correct username, `My name`, member number, plan tier, storage usage, and storage cap.
- [ ] Public traffic sees `Coming soon` instead of live seller, admin, plugins, packages, or store flows.
- [ ] Projects, workspace, settings, and account survive a container restart.
- [ ] Managed writes block cleanly once the free `500 MB` storage cap is exceeded.
- [ ] BYOK-only messaging is visible and the product does not advertise included platform AI usage.
- [ ] Public product copy and metadata say `Forge`, not `JuLia`.
- [ ] If Google OAuth is enabled in production, the full login flow works.
- [ ] If Google OAuth is not enabled, no production auth surface advertises it.

## Sign-off

- Launch gate status:
- Rollback target commit:
- Notes:

## Rollback Steps

# Forge Phase 6 Rollback Steps

Use this only when the currently deployed Forge beta build must be reverted after a failed launch verification or an immediate production regression.

## Inputs to record before rollback

- Current bad commit:
- Last known good commit:
- Server host:
- Time rollback started:

## Rollback procedure

1. SSH into the production host.
2. Change into the Forge app checkout:

```bash
cd /srv/forge/app
```

3. Confirm the working tree is clean and capture the currently deployed commit:

```bash
git status --short
git rev-parse HEAD
```

4. Fetch the latest refs from the private GitHub remote:

```bash
git fetch origin
```

5. Check out the last known good commit or tag:

```bash
git checkout <last-known-good-commit>
```

6. Rebuild and restart the production stack with the frozen production env file:

```bash
docker compose -f docker-compose.prod.yml --env-file dev/deploy/.env.production up -d --build --remove-orphans
```

7. Verify the rollback on the host:

```bash
docker compose -f docker-compose.prod.yml ps
curl -I https://forgefora.com
```

8. Re-run the highest-risk smoke checks: site load, login, account card, workspace boot, and any incident-specific path.

## After rollback

- Record the restored commit hash.
- Note whether SMTP, auth, storage, or route-gating behavior changed after rollback.
- Decide whether `main` needs a revert commit before the next deploy attempt.

## Command Output

### Forge phase 6 backend smoke pack

- Cwd: `.`
- Exit code: `0`
- Command: `C:\Users\jeshw\AppData\Local\Programs\Python\Python310\python.exe -m pytest -q dev/tests/test_forge_phase2_backend_authority.py dev/tests/test_forge_phase6_launch_contract.py dev/tests/test_forge_phase6_launch_smoke.py dev/tests/integration/test_api_routes_integration.py`

### stdout

```text
..................                                                       [100%]
============================== warnings summary ===============================
..\..\..\AppData\Local\Programs\Python\Python310\lib\site-packages\supabase\__init__.py:1
  C:\Users\jeshw\AppData\Local\Programs\Python\Python310\lib\site-packages\supabase\__init__.py:1: DeprecationWarning: The `gotrue` package is deprecated, is not going to receive updates in the future. Please, use `supabase_auth` instead.
    from gotrue.errors import (

dev\backend\main.py:209
  C:\Users\jeshw\Downloads\dev\JuLia\dev\backend\main.py:209: DeprecationWarning: 
          on_event is deprecated, use lifespan event handlers instead.
  
          Read more about it in the
          [FastAPI docs for Lifespan Events](https://fastapi.tiangolo.com/advanced/events/).
          
    @app.on_event("startup")

..\..\..\AppData\Local\Programs\Python\Python310\lib\site-packages\fastapi\applications.py:4495
..\..\..\AppData\Local\Programs\Python\Python310\lib\site-packages\fastapi\applications.py:4495
  C:\Users\jeshw\AppData\Local\Programs\Python\Python310\lib\site-packages\fastapi\applications.py:4495: DeprecationWarning: 
          on_event is deprecated, use lifespan event handlers instead.
  
          Read more about it in the
          [FastAPI docs for Lifespan Events](https://fastapi.tiangolo.com/advanced/events/).
          
    return self.router.on_event(event_type)

dev\backend\main.py:218
  C:\Users\jeshw\Downloads\dev\JuLia\dev\backend\main.py:218: DeprecationWarning: 
          on_event is deprecated, use lifespan event handlers instead.
  
          Read more about it in the
          [FastAPI docs for Lifespan Events](https://fastapi.tiangolo.com/advanced/events/).
          
    @app.on_event("shutdown")

dev/tests/integration/test_api_routes_integration.py::test_auth_flow_signup_me_refresh_logout
  C:\Users\jeshw\AppData\Local\Programs\Python\Python310\lib\site-packages\starlette\testclient.py:437: DeprecationWarning: Setting per-request cookies=<...> is being deprecated, because the expected behaviour on cookie persistence is ambiguous. Set cookies directly on the client instance instead.
    return super().request(

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
18 passed, 6 warnings in 8.37s
```

### stderr

```text
(empty)
```

### Forge phase 6 frontend smoke pack

- Cwd: `dev\frontend`
- Exit code: `0`
- Command: `C:\Program Files\nodejs\npm.cmd run test -- src/app/account/page.test.tsx src/app/plugins/page.test.tsx src/app/auth-guardrails.test.tsx`

### stdout

```text
> julia-web@0.1.0 test
> vitest run src/app/account/page.test.tsx src/app/plugins/page.test.tsx src/app/auth-guardrails.test.tsx


 RUN  v3.2.4 C:/Users/jeshw/Downloads/dev/JuLia/dev/frontend

 ✓ src/app/plugins/page.test.tsx (2 tests) 146ms
 ✓ src/app/auth-guardrails.test.tsx (5 tests) 260ms
 ✓ src/app/account/page.test.tsx (2 tests) 224ms

 Test Files  3 passed (3)
      Tests  9 passed (9)
   Start at  22:24:29
   Duration  2.22s (transform 358ms, setup 1.58s, collect 344ms, tests 631ms, environment 2.63s, prepare 584ms)
```

### stderr

```text
(empty)
```
