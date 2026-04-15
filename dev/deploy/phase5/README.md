# Forge Beta 0.1 Hosted Infrastructure Provisioning

This runbook operationalizes phase `5` of the Forge beta `0.1` launch plan. It prepares the host and external control plane. It does not deploy the application itself.

## Frozen Inputs

- Domain: `forgefora.com`
- DNS control plane: `Spaceship`
- Host provider: `DigitalOcean`
- Host image: `Ubuntu 24.04`
- Starting size: `2 vCPU`, `4 GB RAM`
- Public ports: `22`, `80`, `443`
- TLS path: `Caddy` + `Let's Encrypt`
- Persistent Docker volumes: `caddy_data`, `caddy_config`, `forge_user_data`, `forge_engine_home`
- Server directories: `/srv/forge/releases`, `/srv/forge/config`, `/srv/forge/backups`, `/srv/forge/state`, `/srv/forge/bin`
- Supabase auth mail: real production SMTP provider required before public traffic

## Operator Inputs

- Spaceship access for `forgefora.com`
- DigitalOcean console access
- Private GitHub access or a local copy of this repo
- Supabase project admin access
- SMTP provider credentials for auth email delivery
- An operator workstation with `ssh`, `scp`, and the new SSH keypair

## 1. Generate the SSH keypair

Windows PowerShell:

```powershell
ssh-keygen -t ed25519 -C "forge-beta-operator" -f "$HOME/.ssh/forge_beta_ed25519"
Get-Content "$HOME/.ssh/forge_beta_ed25519.pub"
```

macOS or Linux:

```bash
ssh-keygen -t ed25519 -C "forge-beta-operator" -f "$HOME/.ssh/forge_beta_ed25519"
cat "$HOME/.ssh/forge_beta_ed25519.pub"
```

Add the public key to the new DigitalOcean droplet during creation.

## 2. Create the DigitalOcean droplet

- Create a new droplet with `Ubuntu 24.04`.
- Start at `2 vCPU` and `4 GB RAM`.
- Add the generated SSH public key during droplet setup.
- Keep IPv4 enabled and note the public IP.
- Do not expose extra services or ports beyond the beta contract.

## 3. Verify SSH access from the operator machine

Windows PowerShell:

```powershell
ssh -i "$HOME/.ssh/forge_beta_ed25519" root@<droplet-ip> "hostname && uname -a"
```

macOS or Linux:

```bash
ssh -i "$HOME/.ssh/forge_beta_ed25519" root@<droplet-ip> "hostname && uname -a"
```

If this step fails, stop and fix SSH before touching DNS.

## 4. Bootstrap the host

Copy the phase `5` folder to the server or clone the repository there, then run the bootstrap script as `root`.

Example using `scp` from the repo root:

```bash
scp -i "$HOME/.ssh/forge_beta_ed25519" -r dev/deploy/phase5 root@<droplet-ip>:/root/
ssh -i "$HOME/.ssh/forge_beta_ed25519" root@<droplet-ip>
cd /root/phase5
bash bootstrap_host.sh
```

What the bootstrap script does:

- Verifies the host is `Ubuntu 24.04`
- Installs Docker Engine and the Docker Compose plugin
- Installs Caddy
- Disables the host-level `caddy` service so the Dockerized edge can own ports `80` and `443`
- Opens only `22`, `80`, and `443` with `ufw`
- Creates `/srv/forge/releases`, `/srv/forge/config`, `/srv/forge/backups`, `/srv/forge/state`, and `/srv/forge/bin`
- Creates the persistent Docker volumes needed by the Forge stack

## 5. Verify the host state

Run the verification script on the droplet after bootstrap:

```bash
cd /root/phase5
FORGE_DOMAIN=forgefora.com bash verify_host.sh
```

The verification script checks:

- `Ubuntu 24.04`
- `docker`, `docker compose`, and `caddy`
- Active services for Docker and SSH
- The host-level `caddy` service is inactive
- `ufw` rules for `22`, `80`, and `443`
- Required directories under `/srv/forge`
- Required Docker volumes
- DNS resolution for `forgefora.com`

## 6. Point DNS at the droplet

In Spaceship DNS:

- Create or update the apex `A` record so `forgefora.com` points to the droplet IPv4 address.
- Keep DNS edits in Spaceship for beta `0.1` instead of splitting control across providers.
- Wait for propagation and confirm from the operator machine:

Windows PowerShell:

```powershell
Resolve-DnsName forgefora.com
```

macOS or Linux:

```bash
dig +short forgefora.com
```

## 7. Configure Supabase SMTP

In the Supabase project:

- Set the SMTP host
- Set the SMTP port
- Set the SMTP username
- Set the SMTP password
- Set sender name to `Forge`
- Set sender email to `auth@forgefora.com` or the verified transactional sender for the chosen provider

Do not treat branded inbox hosting as a blocker. The requirement is working auth delivery for signup, reset, and recovery flows.

## 8. Phase 5 exit checklist

- SSH to the droplet works with the generated key
- `forgefora.com` resolves to the droplet public IP
- Docker and the Docker Compose plugin are installed
- Caddy is installed
- Only `22`, `80`, and `443` are opened publicly
- `forge_user_data` and `forge_engine_home` exist as Docker volumes
- `/srv/forge/releases`, `/srv/forge/config`, `/srv/forge/backups`, `/srv/forge/state`, and `/srv/forge/bin` exist
- Supabase SMTP is configured for real auth email delivery
