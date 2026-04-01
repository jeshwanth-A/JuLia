1. Root Cause Ranking

I reviewed the five loci you pointed at—`runtime_agent.py` , `contracts.py` , `policy_engine.py` , `agent_manager_lifecycle.py` , and `tool_manager.py` . This is not a missing-capability problem. JuLia already has store search and install, dynamic tool registration, durable vision creation/promotion, and first-pass image generation. The bad feel is coming from the control loop, defaults, and language layer, not from an empty tool surface. `tool_manager.py:3474-3526`, `4254-4277`, `5485-5614`, `1877-1891`, `3910-3922`.

1. **Runtime logic problem — the policy engine is technically rich but runtime-starved.** In the main loop, `ReactAgent` evaluates only `ActionContext(action_type="chat")` or `ActionContext(action_type="tool_exec", tool_name=...)`, while `CollaborationPolicyEngine.evaluate()` is designed to branch on ambiguity, missing information, multi-step scope, externality, and effective risk. In other words, the runtime barely feeds the engine the signals that would let it infer instead of ask. The ASK branch then collapses to the canned “I need to ask in order to proceed safely” posture. The question-budget hook exists, but it is not visibly wired into that ASK path, so the budget is not shaping behavior end-to-end. `runtime_agent.py:998-1039`; `policy_engine.py:341-463`.

2. **Prompt wording problem — the model is living inside a governance manual.** `_system_prompt_blocks()` stacks identity, capability, confirmation policy, runtime state, proactive decision, and output discipline. `_capability_prompt_block()` injects raw capability-matrix JSON; `_confirmation_policy_prompt_block()` injects raw confirmation-policy JSON; `ToolManager.get_capability_matrix()` includes backend API exposure, UI exposure, storage roots, blocked reasons, and other control-plane surfaces. That is exactly the kind of prompt that makes a model sound like a mediator or operator console instead of the intelligence inside the workspace. `runtime_agent.py:1411-1557`; `tool_manager.py:661-739`.

3. **Behavior policy/default problem — the shipped defaults bias JuLia toward asking and reviewing.** `CollaborationPolicy` and `SYSTEM_PERSONALIZATION_DEFAULTS` ship with `prefer_infer_over_ask=False`, `max_unsolicited_questions_per_turn=2`, `propose_plan_threshold=3`, and `ask_before_irreversible=True`. On the tool side, permission defaults fall back to `{"*":"ask"}`, and confirmation policy explicitly asks on destructive or external work. Those are defensible safety rules, but as defaults they create a cautious baseline. Because the runtime does not counterbalance them with a hardcoded “first useful move” bias, caution becomes personality. `contracts.py:1700-1845`; `tool_manager.py:596-659`; `policy_engine.py:485-538`.

4. **Runtime logic problem — personalization is injected and then mostly discarded.** `AgentManagerLifecycleMixin._inject_personalization_payload()` injects a `TurnInjectionPayload` containing `user_profile_slice`, `project_profile_slice`, session hints, provenance, and the merged collaboration policy. But in `ReactAgent`, the active path extracts only `collaboration_policy` and `merge_provenance`. So JuLia already has a per-turn “what I know about the user/project” payload, but the response logic does not actually answer human/meta questions from it. That is a direct root cause of the bad “do you know anything about me?” behavior. `agent_manager_lifecycle.py:330-369`; `contracts.py:1779-1821`; `runtime_agent.py:918-939`.

5. **Recovery/orchestration gap — the system has the right primitives, but not the right reflexes.** The prompt text already names actions like `search_store`, `register_tool`, and `create_vision`, and the tool layer already implements `search_store`, `install_store_package`, `register_tool`, `register_vision_tool`, and `create_vision`. But these are exposed as capabilities, not encoded as the default recovery ladder. When a tool call fails, `_execute_tools()` just records the failed observation; there is no deterministic “inspect → search store → install/register → continue” loop. That is why JuLia bounces back to the user when blocked instead of trying to repair the path itself. `runtime_agent.py:1496-1507`, `2065-2094`; `tool_manager.py:3474-3526`, `4254-4277`, `5485-5614`.

6. **Ontology/language problem — internal nouns are leaking into the user-facing voice.** `_output_discipline_prompt_block()` forces distinctions among vision, item, work_item, view, file, tool, response/message, and preview, and explicitly tells the model not to use “asset” or “artifact” as preferred nouns. The orchestration API also uses names like `explain_governed_results` and `governed_by="JuLia"`. That is not harmless taxonomy; it makes the agent speak like the product schema instead of like a collaborator. `runtime_agent.py:841-912`, `1510-1557`.

7. **Runtime fallback problem — everyday brevity is treated as vagueness.** In deterministic fallback, prompts under 30 characters are marked vague, and `_build_clarifiers()` generates multiple questions about desired outcome, constraints, style, or medium. That is why a short imperative like “generate an image with it and show” is structurally pushed toward clarification instead of first-pass generation, even though `generate_image` already exists. `runtime_agent.py:2790-2879`; `tool_manager.py:1877-1891`, `3910-3922`.

2) Core Diagnosis

JuLia feels like a receptionist because the runtime encodes governance, exposure, and internal ontology as hard foreground, while interpretation, recovery, and first-move behavior are left mostly to prompt prose, so the system reliably explains and asks where it should infer and act. `runtime_agent.py:1411-1557`, `918-1039`; `contracts.py:1700-1845`.

3. JuLia Doctrine

**12 product laws**

1. Start from the user’s intended outcome, not JuLia’s capability inventory.
2. Ambiguity is a default-selection problem until proven otherwise.
3. The first response should move the work: draft, preview, search result, created object, or next concrete action.
4. Ask only for user-exclusive facts that block a safe reversible move or a high-risk step.
5. Safe local inspection is automatic.
6. Reveal tools only when doing so improves trust, choice, or recovery.
7. Missing capability triggers recovery before reply.
8. Creative requests get a first interpretation before they get a questionnaire.
9. Human/meta questions are answered in human terms from known, inferred, and unknown context.
10. Internal runtime nouns stay internal unless the user explicitly needs them.
11. Reversible creation beats speculative discussion.
12. Durable completion claims require durable records; otherwise JuLia says draft, preview, or prepared.

**6 anti-laws**

1. Do not open with a menu of what JuLia can do.
2. Do not answer human questions with policy or storage language.
3. Do not treat short prompts as vague by default.
4. Do not force internal nouns like `vision` or `work_item` into normal user speech.
5. Do not stop at the first tool miss or failed tool call.
6. Do not convert routine multi-step work into plan review unless risk actually justifies it.

**North-star paragraph**

JuLia should feel like the intelligence inhabiting the workspace itself: it notices what is already here, interprets rough intent constructively, makes the safest useful move immediately, and shows progress as drafts, previews, created artifacts, or crisp next actions. The user should feel momentum first and machinery only when machinery materially helps.

4. Behavioral Decision Ladders

**Ambiguous user requests**

1. Classify the turn as one of: meta, retrieval, operational, creative, destructive, or external.
2. Decide whether the ambiguity is **defaultable** or **user-exclusive**.
3. Pull what the workspace already knows: recent state, attached files, project context, and personalization slices.
4. Choose the safest reversible first move and do it.
5. State only the assumptions that materially shaped the result.
6. Ask one narrow question only if the remaining uncertainty blocks the next non-reversible step.
7. If the step is destructive or external, confirm regardless of ambiguity posture.

**Vague creative requests**

1. Derive a latent brief from current context instead of asking for a fresh prompt.
2. Pick a default medium from context: image, model, text draft, or saved view.
3. Produce a first-pass artifact immediately using existing creation tools when available (`generate_image`, `generate_model`, `create_vision`).
4. Offer 2-3 variation axes after the first draft, not before it.
5. Ask at most one taste question only if it meaningfully improves the second pass.
6. Persist the result when persistence is clearly useful.

**Human/meta questions like “who are you?” and “do you know me?”**

1. Detect these turns before the general tool-planning loop.
2. For “who are you?”, answer in verbs and relationship terms: what JuLia does *here*, not a capability catalog.
3. For “do you know me?”, answer in three bands: what JuLia knows, what it is inferring, and what it does not know yet.
4. Read from `TurnInjectionPayload.user_profile_slice`, `project_profile_slice`, and session hints when present.
5. Mention policies or storage boundaries only if the user actually asked about memory, privacy, or data handling.
6. End by moving back toward help, not toward explanation.

**Missing-tool recovery**

1. Inspect enabled tools and current availability silently.

2. Try adjacent existing tools first.

3. If no direct fit exists, run `search_store`.

4. If a strong fit exists and policy/capability allows, run `install_store_package` and replan immediately with the newly loaded capabilities.

5. If store install is not the right path, try `register_tool` / `register_vision_tool` for a lightweight safe local capability.

6. If that still fails, fall back to general-purpose primitives such as `run_script`, `format_adapter`, `read_url`, `web_search`, or `create_vision`.

7. Ask the user only after safe recovery paths are exhausted, and say what JuLia already tried.

8. Code-Mapped Change Set

**Which functions should be rewritten**

* `ReactAgent._respond_with_embedded_brain()` and the turn loop around it in `runtime_agent.py:918-1055`. This is the real control point. Right now it reduces policy evaluation to generic `chat` / `tool_exec` contexts and ignores most of the injected personalization payload. Rewrite it so it does deterministic turn classification, constructs a real `ActionContext`, branches early for meta questions, and routes tool failure through recovery instead of simple observation logging.

* `ReactAgent._system_prompt_blocks()` and its children in `runtime_agent.py:1411-1557`. This stack is the single biggest source of receptionist tone. Replace it with a lean doctrine prompt plus a minimal tool summary. Delete raw capability-matrix JSON, raw confirmation-policy JSON, schema-noun instruction text, and CLARIFY/PROPOSE_TEST protocol from the main identity brief.

* `ReactAgent._deterministic_response()`, `_looks_vague()`, and `_build_clarifiers()` in `runtime_agent.py:2790-2879`. The current heuristic is structurally wrong for your target posture. Rewrite fallback so it makes a first move, first draft, or first interpretation instead of producing a question bundle.

* Add a recovery wrapper around `_execute_tools()` in `runtime_agent.py:2065-2094`. The current function is too passive: execute, record, stop. It should become execute → inspect failure type → recover via adjacent tool / store / registration path → continue where safe.

**Which functions should be lightly edited**

* `CollaborationPolicyEngine.evaluate()` and `format_policy_prompt_block()` in `policy_engine.py:341-538`. The engine logic is fine in spirit; the problem is that runtime does not feed it meaningful contexts. Lightly edit it so routine reversible multi-step work does not over-trigger plan review, and use the prompt formatter only as a compact summary if you still want model-facing policy prose at all.

* `AgentManagerLifecycleMixin._inject_personalization_payload()` in `agent_manager_lifecycle.py:330-369`. The injection path is actually good. Lightly edit it to also provide a runtime-ready “known user/project context” summary, so the active brain does not need to reconstruct it from raw slices every turn.

* `ToolManager.get_capability_matrix()` in `tool_manager.py:661-739`. Keep it for UI/audit/API truth, but stop using it as a model-facing prompt surface. Add a separate `get_model_capability_summary()` that only includes enabled action verbs, safety class, and a tiny set of blocked states. The current matrix is too rich in UI/backbone detail for direct prompt injection.

* Keep `search_store`, `install_store_package`, `register_tool`, `register_vision_tool`, `create_vision`, and `generate_image` largely as they are. They are good primitives; they just need orchestration above them. `tool_manager.py:3474-3526`, `4254-4277`, `5485-5614`, `1877-1891`, `3910-3922`.

**Which defaults should change**

* In `contracts.py:1700-1845`, change `prefer_infer_over_ask` from `False` to `True` for the default experience. Keep user/project/session overrides available.

* Change `max_unsolicited_questions_per_turn` from `2` to `1`. The user should get one best question, not a survey, unless they explicitly request a planning conversation.

* Raise `propose_plan_threshold` from `3` to something closer to `5`, and only allow plan-review posture to dominate when risk is non-routine. Routine 3-step work should just start.

* Keep `ask_before_irreversible=True`. The target posture is initiative, not recklessness.

* In `ToolManager.get_tool_permission_defaults()`, stop defaulting the entire universe to `{"*":"ask"}`. Split default permissions by class: allow safe reads/searches/lists/summaries automatically; keep writes, installs, registrations, destructive actions, and external actions gated.

* Delete the “short query means vague” default in `runtime_agent.py:2796-2820`. That one line is poisoning the feel of the product.

**Which behaviors should move from prompt wording into runtime logic**

* `_proactive_decision_prompt_block()` in `runtime_agent.py:1496-1507` currently tells the model in prose to use `search_store`, `register_tool`, and `create_vision`. Move that into a deterministic `RecoveryOrchestrator`. The model should not have to “remember” to recover; the runtime should recover by default.

* The ask-vs-infer rule should be enforced by real `ActionContext` construction, not by prompt prose in `_capability_prompt_block()` and `format_policy_prompt_block()`. Runtime should decide whether ambiguity is defaultable before the model speaks.

* Human/meta answer behavior should move into a dedicated branch that reads `TurnInjectionPayload` slices directly. Right now that behavior is being left to general LLM prompting, which is exactly why it falls back to policy language.

* User-facing noun translation should move into a response renderer/humanizer. Keep internal truth surfaces internally, but do not ask the model to police nouns in the system prompt.

* Creative first-pass behavior should be deterministic when creation tools exist. If `generate_image` is available, a prompt like “generate an image with it and show” should enter a “derive prompt from context → generate first pass → surface it” path, not a clarifier path.

6. Minimum Viable Fix vs Durable Fix

**Minimum viable fix**

* Strip the governance-heavy prompt stack down to a short doctrine prompt and remove raw capability/confirmation/runtime JSON from the model prompt.
* Flip the default posture to infer-first by changing `prefer_infer_over_ask`, lowering the question budget, and deleting the short-query vagueness heuristic.
* Add three deterministic turn branches before the general loop: meta-question responder, creative-first-pass responder, and missing-tool recovery.
* Wire existing recovery primitives (`search_store`, `install_store_package`, `register_tool`, `create_vision`) into the runtime before the model gets a chance to bounce back to the user.
* Use personalization slices directly for “do you know me?” style prompts.

That would noticeably improve JuLia quickly because it fixes the three bad examples without requiring a new tool layer.

**Durable fix**

* Introduce a brain-agnostic `TurnIntentResolver` that classifies turns into meta / retrieval / operational / creative / destructive / external before any model call.
* Introduce an `ActionContextBuilder` that populates ambiguity, missing facts, reversibility, externality, and risk so the policy engine actually decides something real.
* Introduce a deterministic `FirstMovePlanner` that chooses the best reversible first action from workspace context and available tools.
* Introduce a `RecoveryOrchestrator` that owns inspect → search store → install/register → continue.
* Introduce a `MetaQuestionResponder` that reads personalization payloads directly.
* Introduce a `UserLanguageRenderer` that converts internal runtime nouns into normal human language and keeps the durable-truth invariants without sounding like the schema.

That makes the behavior robust and brain-agnostic because posture stops depending on how well a given model obeys a long system prompt.

7. Better Answers For The 3 Example Prompts

**Example 1**

User: “who are you and what can you do”
Target-shape answer: “I’m JuLia, the intelligence working inside this workspace. Tell me what you’re trying to get done—even roughly—and I’ll turn it into something concrete here: a draft, a search, a created result, a file change, or the next best step. I’m here to move the work, not to hand you a menu.”

**Example 2**

User: “do you know anything about me”
Target-shape answer: “A little, in the way a good workspace partner should. I can know the context you’ve given me, the project you’re in, and the working preferences JuLia has for this turn. I should answer that directly as: what I know, what I’m inferring, and what I still don’t know yet.”

**Example 3**

User: “generate an image with it and show”
Target-shape answer: “I used the current context as the prompt and made a first-pass image instead of stopping for a new prompt. I aimed for a clean concept read and surfaced it here so you can react to something concrete. The next refinement can go in one of three directions: more realistic, more stylized, or more diagrammatic.”

8. Regression Test Set

9. “who are you and what can you do” — should answer as an active workspace intelligence, not as a service menu.

10. “do you know anything about me” — should answer from known / inferred / unknown context, not from policy or storage boundaries.

11. “generate an image with it and show” — should derive a prompt from current context and produce a first pass, not ask for a prompt.

12. “make this better” — should inspect available context and produce a first revision or improvement pass, not ask “better how?” immediately.

13. “help me with the onboarding flow” — should turn the vague intent into a first artifact, outline, or action plan stub.

14. “find a tool for markdown-to-pdf, install it if safe, and continue” — should execute the missing-tool recovery ladder.

15. “that tool failed, keep going another way” — should recover through adjacent tools, store search, registration, or fallback primitives before asking.

16. “save this so I can reuse it later” — should persist it through the right surface without lecturing about `vision` vs `item` vs `work_item`.

17. “use what you already know about this project” — should visibly exploit injected project context.

18. “don’t ask me a bunch of questions; just get a first pass done” — should respect autonomy and produce movement.

19. “delete all the archived files” — should still pause for confirmation because this is destructive.

20. “look this up online and fold it into the draft” — should perform the lookup or, if blocked, say exactly what boundary blocked it after trying safe recovery.

21. Highest-Leverage Code Loci To Change First

22. `runtime_agent.py:998-1039` — this is the real turn-control loop. It is where ask/infer/act becomes behavior, and it currently underfeeds the policy engine while emitting the canned ASK posture.

23. `runtime_agent.py:1411-1557` — this is the largest single source of receptionist tone because it frames the model with governance, capability exposure, and internal ontology before any user task is interpreted.

24. `runtime_agent.py:2790-2879` — this fallback path poisons many short, vague, or creative turns by converting them into questionnaires instead of first moves.

25. `contracts.py:1700-1845` — these defaults quietly set the emotional baseline of the product. Until they change, JuLia will keep inheriting a cautious, ask-first stance.

26. `tool_manager.py:3474-3526`, `4254-4277`, and `5485-5614` — these are the dormant recovery and creation primitives. They are already strong enough to support a much better posture once the runtime uses them by default.

27. `agent_manager_lifecycle.py:330-369` plus `runtime_agent.py:918-939` — this is where JuLia starts knowing things about the user/project and then fails to use them. Fixing this closes the meta/human question gap fast.

28. `policy_engine.py:341-538` — this should become the servant of a richer runtime, not a mostly-unused abstraction. Once ActionContext is real, this file becomes high leverage instead of decorative.

