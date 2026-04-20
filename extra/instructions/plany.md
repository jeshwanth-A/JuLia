# Phase-First Planning Rules

Use this whenever you write a project plan.

The plan must be built for execution by clean phases. It must not read like scattered tasks, partial carry-over work, or sub-phase churn. The goal is simple: finish one clear phase, freeze it, then move forward with confidence.

## Core intent

- The plan must be phase-first.
- The plan must make execution order obvious.
- The plan must show exactly what is serial and what is parallel.
- The plan must avoid partialness.
- The plan must be designed to use expensive models efficiently.

## Definitions

- `Phase`: a complete execution checkpoint with a clear boundary, clear outputs, and a clear finish condition.
- `Lane`: a parallel track that is allowed only after the required dependency gate is stable.
- `Gate`: the checkpoint that must be stable before later work begins.

## Non-negotiable rules

- Write the plan in exact numbered phases: `Phase 0`, `Phase 1`, `Phase 2`, and so on.
- Every phase must be a real checkpoint, not a vague topic area.
- Every phase must have a concrete start and finish.
- Do not write plans as mixed task piles.
- Do not spread one logical unit of work across many phases unless there is a real dependency reason.
- Do not create hidden dependency chains inside supposed parallel work.
- Do not say "start some of Phase X during Phase Y" unless that work is a named lane with its own gate.
- Do not use sub-phases like `Phase 2A`, `Phase 2B`, `mini-phase`, or similar unless the user explicitly asks for that style.
- Do not let architecture work, implementation work, and polish work blur together.
- If something changes system shape, contracts, data flow, runtime behavior, ownership, or public API, it belongs before broad parallelization.
- If two tracks will keep touching the same interface, they are not truly parallel-safe.
- A phase is not complete until its exit criteria are met.

## What a good phased plan must achieve

1. Break the project into exact phases based on real dependency boundaries.
2. Keep early system-shaping work clear and controlled.
3. Delay parallelization until shared contracts are stable enough.
4. Make each phase complete enough that another agent can execute it without guessing.
5. Separate architecture thinking from implementation throughput.
6. Make model assignment explicit so expensive reasoning is used only where it matters.

## Important instruction about phase design

Do not force a canned sequence of phases.

The agent should think and write the right phases for the actual project. The phases must be derived from the work itself, not copied from a generic template. Different projects may need different phase names, different gates, and different parallel lanes.

What matters is not matching a default phase list. What matters is that the final plan is clean, executable, dependency-aware, and phase-correct.

## Required format for every phase

For every phase, include all of the following:

- `Goal:` what this phase is for.
- `Includes:` what belongs inside this phase.
- `Excludes:` what must not be pulled into this phase.
- `Depends on:` which earlier phases or gates must be complete first.
- `Produces:` the stable outputs created by this phase.
- `Done when:` objective exit criteria.
- `Execution:` `Serial` or `Parallel lane <name>`.
- `Model:` the model that should do this phase.

## Rules for serial vs parallel execution

- Anything that defines system shape should usually be serial.
- Anything that defines contracts, APIs, schemas, ownership boundaries, or runtime assumptions should usually be serial.
- Parallel lanes are allowed only after the required gate is stable.
- Parallel lanes must be independent enough that one lane does not constantly invalidate another.
- If frontend work depends on unstable APIs, keep it blocked.
- If tests depend on unstable behavior, scope them carefully or delay them to the proper gate.
- If one lane produces inputs that another lane needs, either keep them serial or make the stagger explicit.
- Do not parallelize just because the model is slow. Parallelize only where the work is actually independent.

## Model assignment rules

Use models by role, not randomly.

**One model per phase. No exceptions.** If a phase needs architecture thinking (Opus) and then implementation (gpt-5.4), those are two separate phases — an architecture phase that produces a design doc, followed by an implementation phase that executes it. Do not write "Opus for design, then gpt-5.4 for impl" inside a single phase. That is two phases pretending to be one.

- Use `Opus 4.6` for:
  - architecture
  - system design
  - phase design
  - decomposition of large work
  - hard tradeoff decisions
  - dependency analysis
  - "brain" work
  - choosing what should be serial vs parallel
  - designing interfaces, protocols, and abstractions
  - produces: design docs, interface definitions, boundary decisions
- Use `gpt-5.4 xhigh` for:
  - implementation
  - backend work
  - runtime work
  - adapters and integrations
  - API work
  - tests
  - migrations
  - bug fixing
  - documentation tied to implementation
  - most code execution phases
  - mechanical extraction and refactoring
- Use `Gemini 3.1 Pro` for:
  - frontend UI design
  - visual direction
  - layout and interaction ideas
  - design polish
  - interface presentation decisions

## Frontend rule

- Use `Gemini 3.1 Pro` for frontend UI design thinking and visual design direction.
- Use `gpt-5.4 xhigh` for actual implementation unless the task is purely design exploration.
- Do not let frontend implementation start broadly until the relevant backend/API contracts are stable enough.
- If the project has a dedicated frontend folder such as `dev/frontend/`, design can begin earlier only if that work does not depend on unstable contracts.

## Efficiency rule

`gpt-5.4 xhigh` is expensive and slow, so the plan must use it deliberately.

- Spend `Opus 4.6` on thinking, structure, architecture, and sequencing.
- Spend `gpt-5.4 xhigh` on doing the implementation once the path is clear.
- Spend `Gemini 3.1 Pro` on UI design and visual decisions rather than backend reasoning.
- Do not burn `gpt-5.4 xhigh` on avoidable planning churn that should have been settled earlier.
- The better the gate design, the less rework later.

## What to avoid

- No fuzzy plans.
- No giant undifferentiated task lists pretending to be phases.
- No partial implementation in one phase and cleanup of the same thing in three later phases without a real reason.
- No sub-phase sprawl.
- No fake parallelism.
- No architecture drift after implementation lanes have already started.
- No frontend churn caused by unstable backend decisions.

## Output rule for every future plan

After writing the phased plan, always add a short section outside the plan called `How to execute it`.

That section must state plainly:

- which phases run strictly in order
- where parallel lanes begin
- which lanes can run together
- what gate must be stable before each parallel block starts
- which model is assigned to each phase or lane

## Quality bar

If the plan still feels like tasks were dumped into buckets, it is not ready.

If the execution order is still debatable after reading it once, it is not ready.

If agents could accidentally work on overlapping moving targets, it is not ready.

If the plan makes it obvious what to do first, what must be frozen, what can run together, and which model should handle each part, then it is ready.
