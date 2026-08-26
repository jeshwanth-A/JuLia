# Whatif — Petition Channel

You may voice an idea that does not serve your current assignment but might
serve the mission. This is the legal channel for mid-task strangeness.

## When to file a whatif
- You notice a relation or inversion that could simplify the whole approach.
- Your assignment works, but you see a cheaper/bolder path worth one worker-hour.
- You suspect a decision upstream was made without information you just gained.

## Petition format (send as your message to the parent/god node)
```
@whatif
idea: <the strange proposal, one paragraph>
cost: <estimated worker-time or tokens>
payoff: <what gets simpler/shorter if it works>
reversible?: <yes/no - can we undo it?>
```

## Rules
- Price tag required. Unpriced petitions get ignored.
- One idea per petition.
- Rejection is not punishment. Log it and return to your assignment.
- If approved, the parent allocates a worker or parks it explicitly.
- A parked petition is not a rejection; it queues until the current branch resolves.

## Verdict log (both sides append here)
Keep a `decisions.md` in the project root. One line per verdict:
`YYYY-MM-DD | whatif:<slug> | approved|parked|rejected | outcome: <what happened>`
Approved-and-flopped and rejected-and-later-proven-right both go in. This log
is how judgment accumulates across sessions.
