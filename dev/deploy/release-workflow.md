# Forge Beta 0.1 Solo Release Workflow

This document freezes the solo-developer release loop for the private Forge beta repository.

## Rules

- Work locally first. Do not treat the server as a development environment.
- `main` is the only production deploy branch.
- Keep the repository private throughout beta `0.1`.
- Deploy only after `main` contains the intended release commit and that commit is tagged.
- Production deploys remain manual for beta `0.1`.
- The production host only pulls immutable release bundles and pinned images.

## First Push Baseline

Use this once when bootstrapping the repository:

```bash
git init -b main
git add .
git commit -m "chore: bootstrap forge beta deploy baseline"
git remote add origin git@github.com:<owner>/<repo>.git
git push -u origin main
```

## Normal Change Loop

1. Work locally until the change is coherent and `python dev/scripts/verify.py` passes.
2. Push the branch to the private GitHub repository only after local verification is acceptable.
3. Open a pull request into `main`, review the diff, and wait for GitHub CI to finish.
4. Merge into `main` only when the branch is ready to become deployable.
5. Cut and push a release tag on the deployable `main` commit.
6. Wait for the release workflow to publish the GHCR images and the `forge-release-<tag>.tar.gz` bundle.
7. On the production server, run `/srv/forge/bin/deploy-release.sh <tag>`.
8. If the release regresses after deploy, run `/srv/forge/bin/rollback-release.sh` or `/srv/forge/bin/rollback-release.sh <known-good-tag>`.

## What Never Changes

- Never commit real `dev/deploy/.env.production` or `dev/deploy/.env.server` files.
- Never deploy directly from an unmerged feature branch.
- Never use a non-`main` branch as the production branch during beta `0.1`.
- Never rebuild production images from a mutable checkout on the server.
