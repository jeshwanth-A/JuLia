# Forge Beta 0.1 Solo Release Workflow

This document freezes the solo-developer release loop for the private Forge beta repository.

## Rules

- Work locally first. Do not treat the server as a development environment.
- `main` is the only production deploy branch.
- Keep the repository private throughout beta `0.1`.
- Deploy only after `main` contains the intended release commit.
- Production deploys remain manual for beta `0.1`.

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
5. On the production server, run `bash dev/deploy/deploy-main.sh` from the checked-out repository.

## What Never Changes

- Never commit real `dev/deploy/.env.production` or `dev/deploy/.env.server` files.
- Never deploy directly from an unmerged feature branch.
- Never use a non-`main` branch as the production branch during beta `0.1`.
