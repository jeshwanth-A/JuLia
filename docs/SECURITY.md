# Security Policy

JuLia includes security-sensitive surfaces across auth and session handling,
runtime tool execution, package and plugin loading, and persistent state
migration.

## Reporting a vulnerability

Please do not open a public issue for suspected vulnerabilities.

Instead, contact the maintainer privately with:

- a clear description of the issue
- reproduction steps or proof of concept
- affected files, routes, or runtime surfaces
- impact and any suggested mitigation

## Security posture

- Runtime hardening details are documented in `extra/docs/julia.md`
- Current checklist results live in `extra/reports/prod1-security.md`
- Verification coverage is summarized in `extra/reports/prod1-verification.md`

Reported issues should be reproduced, triaged, and fixed before public
disclosure whenever possible.
