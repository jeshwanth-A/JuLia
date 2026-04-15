# Forge Beta 0.1 Hosted Infrastructure Doctrine v1

Status: Accepted
Owner: Jeshwanth
Scope: Freezes the operator-side infrastructure contract for Forge beta `0.1`, covering host provider, DNS control plane, SSH access, firewall exposure, persistent runtime volumes, TLS, and Supabase SMTP delivery.

Master plan reference: `JuLia/extra/jplan/forge-beta-0.1-launch-plan.md`
Depends on: `JuLia/extra/docs/adr/forge-beta-0.1-production-topology-doctrine-v1.md`

## Decision Order

When there is a conflict, follow this order:

1. This doctrine for hosted infrastructure and operator-side provisioning.
2. `forge-beta-0.1-production-topology-doctrine-v1.md` for deploy shape and secrets contract.
3. `forge-beta-0.1-launch-plan.md` for sequencing and exit criteria.
4. Versioned provisioning assets in `dev/deploy/phase5/`.

## Frozen Decisions

### Domain and DNS

- Public domain: `forgefora.com`
- Registrar and active DNS control plane for beta `0.1`: `Spaceship`
- DNS edits must stay in the provider panel actually used during beta so cutovers and rollback stay simple.
- The required public DNS path is an apex `A` record pointing `forgefora.com` at the production droplet IPv4 address.

### Host Provider and Shape

- First production host provider: `DigitalOcean`
- First production host image: `Ubuntu 24.04`
- Starting droplet size: `2 vCPU` and `4 GB RAM`
- Scaling beyond that size is allowed only if launch verification proves the baseline is insufficient.

### Remote Access and Host Access Policy

- Remote access is SSH-key-only.
- Password SSH access is outside the beta `0.1` contract.
- The operator must verify SSH reachability from the workstation before launch traffic.

### Firewall and Public Exposure

- The only required inbound TCP ports are `22`, `80`, and `443`.
- No other public ingress should be opened for beta `0.1`.
- TLS terminates in `Caddy`.

### Persistent Runtime State

- Persistent Docker volumes required on the host:
  - `caddy_data`
  - `caddy_config`
  - `forge_user_data`
  - `forge_engine_home`
- Server directories required for operator control and backup staging:
  - `/srv/forge/releases`
  - `/srv/forge/config`
  - `/srv/forge/backups`
  - `/srv/forge/state`
  - `/srv/forge/bin`

### TLS

- TLS is provided by `Caddy` using free certificates from `Let's Encrypt`.
- Beta `0.1` does not buy registrar-managed SSL certificates.

### SMTP

- Supabase auth email delivery must use a real production SMTP provider before public traffic.
- Branded inbox hosting is optional and separate from auth delivery.
- The required sender path for beta `0.1` is transactional auth mail, not full hosted mailboxes.

## Versioned Repo Surfaces

- `dev/backend/forge_config.py` for importable infrastructure constants.
- `dev/deploy/README.md` for the deploy contract.
- `dev/deploy/phase5/README.md` for the operator runbook.
- `dev/deploy/phase5/bootstrap_host.sh` for Ubuntu host bootstrap.
- `dev/deploy/phase5/verify_host.sh` for on-host verification.

## Exit Criteria Mapping

Phase `5` is green only when all of the following are true:

- The server is reachable over SSH with the provisioned key.
- `forgefora.com` resolves to the production droplet.
- Docker, Docker Compose plugin, and Caddy are installed on the Ubuntu `24.04` host.
- The required ports are the only public ingress ports.
- `forge_user_data` and `forge_engine_home` persist on the host.
- Supabase SMTP is configured for real auth email delivery.
