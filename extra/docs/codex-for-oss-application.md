# Codex for Open Source application notes

Use your real first name, last name, ChatGPT-account email, GitHub username,
public repository URL, and OpenAI Organization ID when filling the form.

## Recommended selections

- Role: `Primary maintainer`
- Interested in: `API credits for my project`
- Codex Security: select only if you want to justify security review for the
  public GitHub repo

## Draft answers

### Describe your role: are you a primary or core maintainer?

I am the primary maintainer and solo owner of JuLia. I set the architecture,
review and merge changes, handle issue triage, keep runtime and API contracts
stable, manage release readiness, and run verification before shipping changes.

### Why does this repository qualify?

JuLia is a public web-first CAD assistant stack with a Next.js frontend,
FastAPI backend, an embedded workspace engine under `dev/engine` derived from
OpenCode, shared API contracts, and documented verification and
runtime-hardening workflows. I maintain the core repo and use it to keep
agent-assisted CAD workflows stable across auth, state, tool execution,
migrations, and release readiness.

### Why does your project need Codex Security?

JuLia has security-sensitive surfaces across auth and session handling, runtime
tool execution, package and plugin loading, and persistent state migration.
Codex Security would help surface likely vulnerabilities in the connected
GitHub repo with evidence-backed findings and suggested fixes, so I can review
faster, reduce false positives, and harden releases before they ship.

### How will you use API credits for your project?

I will use API credits for maintainer automation: issue triage, pull request
review, OpenAPI and generated-contract checks, regression verification, release
prep, and repeatable repository-health workflows. The goal is to reduce solo
maintainer load while keeping every code and release decision human-reviewed.

### Anything else we should know?

I am the solo owner and primary maintainer, so architecture decisions, review,
release prep, and regression control all flow through me. JuLia already has
verification gates and runtime-hardening documentation, which makes it a good
fit for disciplined Codex-assisted maintenance rather than unreviewed
automation.
