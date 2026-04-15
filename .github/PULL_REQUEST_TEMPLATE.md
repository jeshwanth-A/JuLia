## Release Contract

Work locally first. Push only after local verification is acceptable. Merge only when the branch is ready for `main`. Production deploys happen from an immutable tagged release, never from a feature branch or a mutable server checkout.

- [ ] Local verification is complete or any exceptions are explained below.
- [ ] No real secrets or live deploy env files were added to the diff.
- [ ] This PR targets `main`, the only production deploy branch.
- [ ] Any production env or runbook impact is documented below.

## Deploy Notes

- Deploy impact:
- Env changes:
- Release tag to cut after merge:
- Manual operator step after release publish:
