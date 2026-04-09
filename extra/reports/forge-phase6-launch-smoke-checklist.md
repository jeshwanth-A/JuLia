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
