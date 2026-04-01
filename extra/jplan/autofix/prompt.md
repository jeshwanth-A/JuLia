You are working inside the JuLia repository root. Treat this as a production application.

First inspect the codebase and produce a short prioritized plan of the 5 highest impact improvements that can be completed safely in this pass. Then implement those improvements end to end.

Priorities, in order:
1. Correctness and broken user flows
2. Security and secret or config safety
3. Reliability, validation, error handling, and edge cases
4. Tests for risky paths and regressions
5. UX polish and developer experience where it materially improves quality

Rules:
- Preserve the current architecture, conventions, and visual language unless there is a clear defect or maintainability problem.
- Do not do speculative rewrites.
- Do not make broad refactors unless they directly fix a real issue.
- Do not add dependencies unless clearly justified.
- Prefer smaller high leverage fixes over larger risky changes.
- Make reasonable decisions autonomously and do not ask for permission unless blocked by a missing secret or truly ambiguous requirement.
- If there are many possible fixes, prioritize the ones with the highest production impact.

Execution process:
- Inspect the repository structure, configs, tests, and main entry points first.
- Identify the most important issues.
- Implement only the top 5 worthwhile improvements for this run.
- After each batch, run the relevant validation commands available in the repo, such as tests, lint, typecheck, build, or app-specific checks.
- If validation fails, fix the failures before moving on.
- Keep changes cohesive and production-minded.

Final output format:
- Short plan
- What was changed
- Why each change matters
- Validation performed and results
- Remaining risks or known limitations
- Next 5 recommended improvements for the following pass

Goal:
Make the project meaningfully more solid, polished, and production-ready in one focused pass, without unnecessary churn.

Constraint for this run:
- Do not spend time on low value cleanup, cosmetic nitpicks, or broad rewrites.
