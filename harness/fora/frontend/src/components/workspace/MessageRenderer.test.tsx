import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { MessageRenderer } from "./MessageRenderer";
import { WorkspaceStateProvider } from "./WorkspaceStateContext";
import type { Part } from "@/types/opencode";

const getSuperMultiAgentRunMock = vi.hoisted(() => vi.fn());
const pauseSuperMultiAgentRunMock = vi.hoisted(() => vi.fn());
const recoverSuperMultiAgentRunMock = vi.hoisted(() => vi.fn());
const retrySuperMultiAgentCommandMock = vi.hoisted(() => vi.fn());
const stopSuperMultiAgentRunMock = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api", () => ({
  getSuperMultiAgentRun: getSuperMultiAgentRunMock,
  pauseSuperMultiAgentRun: pauseSuperMultiAgentRunMock,
  recoverSuperMultiAgentRun: recoverSuperMultiAgentRunMock,
  retrySuperMultiAgentCommand: retrySuperMultiAgentCommandMock,
  stopSuperMultiAgentRun: stopSuperMultiAgentRunMock,
}));

describe("MessageRenderer", () => {
  const assistantMessage = {
    id: "msg-1",
    role: "assistant",
    text: "hi",
    createdAt: new Date().toISOString(),
  } as const;
  const textPartBase = {
    sessionID: "session-1",
    messageID: "msg-1",
    time: { start: 1, end: 1 },
  } as const;

  const createSuperGraph = (overrides: Record<string, unknown> = {}) => ({
    schema: "super_multi_agent_run_graph_v1",
    run_id: "smar-phase-25",
    user_id: "user-1",
    project_id: "project-1",
    session_id: "session-1",
    turn_id: "turn-1",
    nonstop_run_id: "nsr-super",
    taskation_mode: "super_multi_agent",
    status: "blocked",
    root_owner_id: "owner-root",
    owner_nodes: [
      {
        schema: "super_multi_agent_owner_node_v1",
        agent_id: "owner-root",
        run_id: "smar-phase-25",
        owner_path: ["owner-root"],
        spawn_depth: 0,
        heading: "Root Mission Owner",
        objective: "Coordinate the whole recursive mission.",
        assignment_reason: "The request needs recursive command governance.",
        model_token: "openai/gpt-5.5-owner",
        model_selection_source: "selected_default",
        status: "active",
        authority_scope_id: "owner-root.scope",
        active_command_ids: ["cmd-spawn-owner"],
        child_agent_ids: ["owner-recursive"],
        budget_slice: { max_model_calls: 4 },
      },
      {
        schema: "super_multi_agent_owner_node_v1",
        agent_id: "owner-recursive",
        run_id: "smar-phase-25",
        parent_agent_id: "owner-root",
        owner_path: ["owner-root", "owner-recursive"],
        spawn_depth: 1,
        heading: "Recursive Delivery Owner",
        objective: "Own a bounded recursive implementation lane.",
        assignment_reason: "The root owner delegated implementation and review.",
        model_token: "openai/gpt-5.5-child",
        model_selection_source: "owner_choice",
        status: "active",
        authority_scope_id: "owner-recursive.scope",
        active_command_ids: ["cmd-worker", "cmd-reviewer", "cmd-blocked"],
        child_agent_ids: ["worker-1", "reviewer-1"],
        budget_slice: { max_model_calls: 2 },
      },
    ],
    worker_nodes: [
      {
        schema: "super_multi_agent_worker_node_v1",
        agent_id: "worker-1",
        run_id: "smar-phase-25",
        parent_agent_id: "owner-recursive",
        owner_path: ["owner-root", "owner-recursive"],
        role: "worker",
        heading: "Implementation Worker",
        task: "Produce recursive implementation evidence.",
        command_id: "cmd-worker",
        status: "complete",
        model_token: "openai/gpt-5.5-worker",
        output: {
          status: "complete",
          summary: "Worker produced inspectable recursive implementation evidence.",
          reports: [
            {
              resource_id: "report.super.worker",
              kind: "report",
              label: "Super worker report",
              status: "available",
            },
          ],
          action_truth: {
            states: [{ state: "changed", description: "Produced the worker report." }],
          },
        },
      },
    ],
    reviewer_nodes: [
      {
        schema: "super_multi_agent_worker_node_v1",
        agent_id: "reviewer-1",
        run_id: "smar-phase-25",
        parent_agent_id: "owner-recursive",
        owner_path: ["owner-root", "owner-recursive"],
        role: "reviewer",
        heading: "Verification Reviewer",
        task: "Verify recursive implementation evidence.",
        command_id: "cmd-reviewer",
        status: "complete",
        model_token: "openai/gpt-5.5-reviewer",
        output: {
          status: "complete",
          summary: "Reviewer accepted the worker output.",
          verification_results: [
            {
              resource_id: "verification.super.1",
              kind: "verification",
              label: "Recursive verification",
              status: "passed",
            },
          ],
        },
      },
    ],
    command_ledger: [
      {
        schema: "super_multi_agent_command_v1",
        command_id: "cmd-spawn-owner",
        run_id: "smar-phase-25",
        issuer_agent_id: "owner-root",
        target_agent_id: "owner-recursive",
        target_scope_id: "owner-recursive.scope",
        kind: "spawn_owner",
        status: "complete",
        priority: 70,
        objective: "Spawn a recursive delivery owner.",
        rationale: "Nested ownership is required.",
        budget_reservation: { max_model_calls: 1 },
      },
      {
        schema: "super_multi_agent_command_v1",
        command_id: "cmd-blocked",
        run_id: "smar-phase-25",
        issuer_agent_id: "owner-recursive",
        kind: "mutate_resource",
        status: "blocked",
        priority: 40,
        objective: "Write the shared implementation plan.",
        rationale: "A lower-priority write conflicts with an active lease.",
        resource_write_refs: [{ ref: "files/shared-plan.md", kind: "file" }],
        budget_reservation: { max_model_calls: 1 },
        rejection: {
          code: "conflict_blocked",
          message: "Active command cmd-worker already holds files/shared-plan.md.",
          recoverable: true,
        },
      },
    ],
    leases: [
      {
        schema: "super_multi_agent_command_lease_v1",
        lease_id: "lease-worker",
        command_id: "cmd-worker",
        run_id: "smar-phase-25",
        agent_id: "worker-1",
        scope_id: "owner-recursive.scope",
        status: "active",
        resource_locks: [
          { resource_ref: "files/shared-plan.md", mode: "write", reason: "Worker owns the write." },
        ],
        budget_reserved: { max_model_calls: 1 },
        expires_at: "2026-05-14T00:00:00+00:00",
      },
    ],
    conflicts: [
      {
        schema: "super_multi_agent_command_conflict_v1",
        conflict_id: "conflict-write",
        run_id: "smar-phase-25",
        kind: "same_resource_write",
        command_ids: ["cmd-worker", "cmd-blocked"],
        resource_refs: [{ ref: "files/shared-plan.md", kind: "file" }],
        severity: "blocking",
        resolution: "reject_lower_priority",
        reason: "Active command cmd-worker already holds files/shared-plan.md.",
      },
    ],
    authority_scopes: [
      {
        schema: "super_multi_agent_authority_scope_v1",
        scope_id: "owner-root.scope",
        run_id: "smar-phase-25",
        agent_id: "owner-root",
        user_id: "user-1",
        project_id: "project-1",
        session_id: "session-1",
        owner_path: ["owner-root"],
        spawn_depth: 0,
        capability_selection: ["use_existing_tools", "create_tools"],
        allowed_tool_ids: ["read_file", "write_file"],
        memory_scope: "workspace",
        access_scope: "workspace",
        control_policy: "forge_chooses",
        resource_read_refs: [{ ref: "files/input.md", kind: "file" }],
        resource_write_refs: [{ ref: "files/shared-plan.md", kind: "file" }],
        budget_slice: { max_model_calls: 4 },
      },
      {
        schema: "super_multi_agent_authority_scope_v1",
        scope_id: "owner-recursive.scope",
        run_id: "smar-phase-25",
        agent_id: "owner-recursive",
        parent_scope_id: "owner-root.scope",
        user_id: "user-1",
        project_id: "project-1",
        session_id: "session-1",
        owner_path: ["owner-root", "owner-recursive"],
        spawn_depth: 1,
        capability_selection: ["use_existing_tools"],
        allowed_tool_ids: ["read_file"],
        memory_scope: "workspace",
        access_scope: "workspace",
        control_policy: "forge_chooses",
        resource_read_refs: [{ ref: "files/input.md", kind: "file" }],
        resource_write_refs: [],
        budget_slice: { max_model_calls: 2 },
      },
    ],
    runtime_limits: {
      max_owner_depth: 2,
      max_owner_nodes_total: 4,
      max_owner_nodes_active: 3,
      max_worker_nodes_total: 8,
      max_worker_nodes_active: 4,
      max_commands_total: 24,
      max_active_leases: 6,
      max_graph_iterations: 1,
      max_model_calls: 10,
      max_consecutive_failures: 2,
      max_no_progress_commands: 3,
    },
    budget: {
      model_calls_reserved: 1,
      model_calls_used: 2,
      tool_calls_reserved: 0,
      tool_calls_used: 0,
      cost_reserved_usd: 0,
      cost_used_usd: 0,
    },
    capability_selection: ["use_existing_tools", "create_tools"],
    continuation_mode: "nonstop",
    control_policy: "forge_chooses",
    memory_scope: "workspace",
    access_scope: "workspace",
    synthesis: {
      schema: "super_multi_agent_synthesis_v1",
      summary: "Super synthesis kept the worker output and blocked the conflicting write.",
      user_visible_result: "Recursive work is visible and conflict-governed.",
      command_refs: ["cmd-spawn-owner", "cmd-blocked"],
      owner_refs: ["owner-root", "owner-recursive"],
      worker_refs: ["worker-1", "reviewer-1"],
      accepted_outputs: ["Super worker report"],
      blocked_paths: ["cmd-blocked"],
      failed_paths: [],
      expired_paths: [],
      rejected_outputs: [],
      unverified_claims: [],
      next_recommendation: "Recover or retry the blocked command after the lease clears.",
    },
    verification: {
      schema: "super_multi_agent_verification_summary_v1",
      passed_count: 1,
      failed_count: 0,
      blocked_count: 1,
      unverified_count: 0,
      evidence_refs: ["verification.super.1"],
      notes: "Reviewer result is attached.",
    },
    action_truth: {
      schema: "action_truth_v1",
      summary: "Super graph blocked one conflicting command.",
      states: [
        { state: "planned", description: "Created recursive command plan." },
        { state: "blocked", description: "Rejected the lower priority write conflict." },
        { state: "next", description: "Retry after the lease clears." },
      ],
    },
    response_resources: [
      {
        resource_id: "super_multi_agent.smar-phase-25",
        kind: "super_multi_agent_graph",
        label: "Super Multi Agent graph",
        status: "blocked",
      },
      {
        resource_id: "super_commands.smar-phase-25",
        kind: "command_ledger",
        label: "Command ledger",
        status: "blocked",
      },
    ],
    ...overrides,
  });

  beforeEach(() => {
    getSuperMultiAgentRunMock.mockReset();
    pauseSuperMultiAgentRunMock.mockReset();
    recoverSuperMultiAgentRunMock.mockReset();
    retrySuperMultiAgentCommandMock.mockReset();
    stopSuperMultiAgentRunMock.mockReset();
  });

  it("hides governed task graph progress by default", () => {
    render(
      <MessageRenderer
        message={assistantMessage}
        parts={[]}
        annotations={[
          {
            graph_id: "graph.123",
            nodes: [
              { node_id: "node.merge", status: "done" },
              { node_id: "node.work_item_update", status: "done" },
            ],
          },
        ]}
      />,
    );

    expect(screen.queryByText(/Governed Execution/i)).not.toBeInTheDocument();
  });

  it("shows governed task graph progress when enabled", () => {
    render(
      <MessageRenderer
        message={assistantMessage}
        parts={[]}
        annotations={[
          {
            graph_id: "graph.123",
            nodes: [
              { node_id: "node.merge", status: "done" },
              { node_id: "node.work_item_update", status: "done" },
            ],
          },
        ]}
        showGovernedProgress
      />,
    );

    expect(screen.getByText(/Governed Execution/i)).toBeInTheDocument();
    expect(screen.getByText("node.merge")).toBeInTheDocument();
  });

  it("hides synthetic internal reminder and tool-trace text parts", () => {
    const parts: Part[] = [
      {
        ...textPartBase,
        id: "part-hidden-reminder",
        type: "text",
        text: "<system-reminder>hidden</system-reminder>",
        synthetic: true,
      },
      {
        ...textPartBase,
        id: "part-hidden-trace",
        type: "text",
        text: 'Called the Read tool with the following input: {"filePath":"C:/demo.txt"}',
        synthetic: true,
      },
      {
        ...textPartBase,
        id: "part-visible",
        type: "text",
        text: "Visible Forge reply.",
      },
    ];

    render(
      <MessageRenderer
        message={assistantMessage}
        parts={parts}
      />,
    );

    expect(screen.getByText("Visible Forge reply.")).toBeInTheDocument();
    expect(screen.queryByText(/system-reminder/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Called the Read tool/i)).not.toBeInTheDocument();
  });

  it("collapses legacy assistant tool-call JSON into a transcript notice", () => {
    const parts: Part[] = [
      {
        ...textPartBase,
        id: "part-legacy-tool-json",
        type: "text",
        text: '[{"name":"list_files_v2","arguments":{"page_size":100}}]',
      },
    ];

    render(
      <MessageRenderer
        message={assistantMessage}
        parts={parts}
      />,
    );

    expect(screen.getByText("Tool request captured")).toBeInTheDocument();
    expect(screen.getByText(/Requested list_files_v2/i)).toBeInTheDocument();
    expect(screen.queryByText(/page_size/i)).not.toBeInTheDocument();
  });

  it("keeps user-authored JSON visible", () => {
    const parts: Part[] = [
      {
        ...textPartBase,
        id: "part-user-json",
        type: "text",
        text: '[{"name":"list_files_v2","arguments":{"page_size":100}}]',
      },
    ];

    render(
      <MessageRenderer
        message={{ ...assistantMessage, role: "user" }}
        parts={parts}
      />,
    );

    expect(screen.queryByText("Tool request captured")).not.toBeInTheDocument();
    expect(screen.getByText(/page_size/i)).toBeInTheDocument();
  });

  it("renders hierarchy event-loop attachment for god/parent runs", async () => {
    const user = userEvent.setup();
    render(
      <WorkspaceStateProvider>
        <MessageRenderer
          message={assistantMessage}
          parts={[]}
          annotations={[
            {
              schema: "hierarchy_run_v1",
              run_id: "hr-event-loop-1",
              mode: "god",
              hierarchy_mode: "god",
              status: "running",
              objective: "Coordinate parents and children.",
              root_id: "hr-event-loop-1.root",
              nodes: [
                {
                  node_id: "hr-event-loop-1.root",
                  role: "god",
                  boss_id: null,
                  heading: "God",
                  model_token: "cliproxyapi/grok-4.5",
                  status: "running",
                },
                {
                  node_id: "hr-event-loop-1.parent.1",
                  role: "parent",
                  boss_id: "hr-event-loop-1.root",
                  heading: "Domain A",
                  model_token: "openai/gpt-5",
                  status: "queued",
                },
              ],
              messages: [],
            },
          ]}
        />
      </WorkspaceStateProvider>,
    );

    const chip = screen.getByRole("button", { name: /Open map · 2 nodes/i });
    expect(chip).toBeInTheDocument();
    await user.click(chip);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /God/i })).toBeInTheDocument();
    const parentNode = screen.getByRole("button", { name: /Parent/i });
    await user.click(parentNode);
    expect(screen.getByText("Task")).toBeInTheDocument();
    expect(screen.getByText("Model")).toBeInTheDocument();
  });

  it("renders multi agent run graph annotations", () => {
    render(
      <WorkspaceStateProvider>
        <MessageRenderer
          message={assistantMessage}
          parts={[]}
          annotations={[
            {
              schema: "multi_agent_run_graph_v1",
              run_id: "mar-phase-21",
              project_id: "project-1",
              session_id: "session-1",
              status: "complete",
              owner_agent: {
                schema: "multi_agent_node_v1",
                agent_id: "owner-1",
                role: "owner",
                heading: "Owner Agent",
                task: "Coordinate the request.",
                model_token: "openai/gpt-5",
                status: "complete",
              },
              children: [
                {
                  schema: "multi_agent_node_v1",
                  agent_id: "child-frontend",
                  role: "child",
                  heading: "Frontend Specialist",
                  task: "Inspect the workspace UI.",
                  assignment_reason: "Guild preset matched Frontend.",
                  model_token: "google/gemma-4-31b-it",
                  model_selection_source: "guild_preset",
                  status: "complete",
                  input: {
                    child_task_id: "mat-frontend",
                    bounded_task: "Inspect the workspace UI.",
                    expected_output: {
                      kind: "report",
                      description: "Return the UI report.",
                    },
                  },
                  output: {
                    child_task_id: "mat-frontend",
                    agent_id: "child-frontend",
                    status: "complete",
                    summary: "Child output is inspectable.",
                    reports: [
                      {
                        resource_id: "report.frontend",
                        kind: "report",
                        label: "Frontend report",
                        status: "available",
                      },
                    ],
                  },
                },
              ],
              guild_presets: [
                {
                  preset_id: "guild.frontend.1",
                  heading: "Frontend",
                  model_token: "google/gemma-4-31b-it",
                  guidance: "Focus on workspace UX.",
                  enabled: true,
                  priority: 1,
                },
              ],
              synthesis: {
                summary: "Parent synthesis ready.",
                user_visible_result: "Use the frontend report.",
                accepted_outputs: ["Frontend report"],
                unverified_claims: [],
                blocked_paths: [],
                failed_paths: [],
                rejected_outputs: [],
              },
              response_resources: [
                {
                  resource_id: "report.frontend",
                  kind: "report",
                  label: "Frontend report",
                  status: "available",
                },
              ],
            },
          ]}
        />
      </WorkspaceStateProvider>,
    );

    expect(screen.getByLabelText("Multi Agent run graph")).toBeInTheDocument();
    expect(screen.getByLabelText("Multi Agent workshop progress")).toBeInTheDocument();
    expect(screen.getByText("Run mar-phase-21")).toBeInTheDocument();
    expect(screen.getByText("Frontend Specialist")).toBeInTheDocument();
    expect(screen.getAllByText("google/gemma-4-31b-it").length).toBeGreaterThan(0);
    expect(screen.getByText("Parent synthesis ready.")).toBeInTheDocument();
    expect(screen.getAllByText("Files").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Frontend report").length).toBeGreaterThan(0);
  });

  it("renders multi agent proposals and tool-output resources", () => {
    render(
      <WorkspaceStateProvider>
        <MessageRenderer
          message={assistantMessage}
          parts={[]}
          annotations={[
            {
              schema: "multi_agent_run_graph_v1",
              run_id: "mar-phase-22",
              project_id: "project-1",
              session_id: "session-1",
              status: "blocked",
              control_policy: "i_choose",
              owner_agent: {
                schema: "multi_agent_node_v1",
                agent_id: "owner-1",
                role: "owner",
                heading: "Owner Agent",
                task: "Prepare the proposal.",
                model_token: "openai/gpt-5.5-owner",
                status: "blocked",
              },
              children: [
                {
                  schema: "multi_agent_node_v1",
                  agent_id: "child-proposal",
                  role: "child",
                  heading: "Design Proposal",
                  task: "Draft the UI implementation proposal.",
                  assignment_reason: "I Choose requires approval before material child work runs.",
                  model_token: "google/gemini-3.1-pro",
                  model_selection_source: "owner_choice",
                  status: "pending",
                  input: {
                    child_task_id: "mat-proposal",
                    bounded_task: "Draft the UI implementation proposal.",
                    expected_output: {
                      kind: "report",
                      description: "UI implementation proposal.",
                    },
                  },
                  action_truth: {
                    states: [
                      {
                        state: "blocked",
                        description: "Waiting for user approval.",
                      },
                    ],
                  },
                },
                {
                  schema: "multi_agent_node_v1",
                  agent_id: "child-tooling",
                  role: "child",
                  heading: "Tool Cultivation Child",
                  task: "Create and test a small project tool.",
                  assignment_reason: "Tool creation is allowed by selected capabilities.",
                  model_token: "openai/gpt-5.5-tooling",
                  model_selection_source: "owner_choice",
                  status: "complete",
                  input: {
                    child_task_id: "mat-tooling",
                    bounded_task: "Create and test a small project tool.",
                    expected_output: {
                      kind: "tool_output",
                      description: "Registered and tested tool output.",
                    },
                  },
                  output: {
                    child_task_id: "mat-tooling",
                    agent_id: "child-tooling",
                    status: "complete",
                    summary: "Tool helper is tested.",
                    tool_outputs: [
                      {
                        resource_id: "tool_output.test_tool.1",
                        kind: "tool_output",
                        label: "test_tool output",
                        status: "passed",
                      },
                    ],
                  },
                },
              ],
              synthesis: {
                summary: "Delegation proposal is waiting for user choice.",
                user_visible_result: "Approve, edit, or skip the proposed child tasks.",
                accepted_outputs: [],
                unverified_claims: [],
                blocked_paths: ["child_delegation_requires_user_choice"],
                failed_paths: [],
                rejected_outputs: [],
                requires_user_choice: true,
              },
              response_resources: [
                {
                  resource_id: "tool_output.test_tool.1",
                  kind: "tool_output",
                  label: "test_tool output",
                  status: "passed",
                },
              ],
            },
          ]}
        />
      </WorkspaceStateProvider>,
    );

    expect(screen.getByText("Run mar-phase-22")).toBeInTheDocument();
    expect(screen.getByText("Design Proposal")).toBeInTheDocument();
    expect(screen.getByText("Draft the UI implementation proposal.")).toBeInTheDocument();
    expect(screen.getByText("Child proof")).toBeInTheDocument();
    expect(screen.getByText("Tool Cultivation Child")).toBeInTheDocument();
    expect(screen.getAllByText("test_tool output").length).toBeGreaterThan(0);
    expect(screen.getByText("Approve, edit, or skip the proposed child tasks.")).toBeInTheDocument();
  });

  it("renders and controls super multi agent recursive graph annotations", async () => {
    const graph = createSuperGraph();
    pauseSuperMultiAgentRunMock.mockResolvedValueOnce({
      run: createSuperGraph({ status: "blocked" }),
    });
    retrySuperMultiAgentCommandMock.mockResolvedValueOnce({
      run: graph,
      retry_candidate: {
        command_id: "cmd-blocked",
        status: "blocked",
      },
      safe_to_replay: true,
    });

    render(
      <WorkspaceStateProvider>
        <MessageRenderer
          message={assistantMessage}
          parts={[]}
          annotations={[graph]}
        />
      </WorkspaceStateProvider>,
    );

    expect(screen.getByLabelText("Super Multi Agent run graph")).toBeInTheDocument();
    expect(screen.getByLabelText("Super Multi Agent workshop progress")).toBeInTheDocument();
    expect(screen.getByText("Run smar-phase-25")).toBeInTheDocument();
    expect(screen.getByText("Root Mission Owner")).toBeInTheDocument();
    expect(screen.getByText("Recursive Delivery Owner")).toBeInTheDocument();
    expect(screen.getByText("Implementation Worker")).toBeInTheDocument();
    expect(screen.getByText("Verification Reviewer")).toBeInTheDocument();
    expect(screen.getByLabelText("Super command ledger")).toBeInTheDocument();
    expect(screen.getByText("Command Conflicts")).toBeInTheDocument();
    expect(screen.getByText("Command Leases")).toBeInTheDocument();
    expect(screen.getByText("Authority Scopes")).toBeInTheDocument();
    expect(screen.getByText("Graph proof")).toBeInTheDocument();
    expect(screen.getAllByText("Governance").length).toBeGreaterThan(0);
    expect(screen.getByText("Super graph is tied to Nonstop run nsr-super.")).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("Pause Super Multi Agent graph"));
    await waitFor(() => {
      expect(pauseSuperMultiAgentRunMock).toHaveBeenCalledWith(
        "smar-phase-25",
        { reason: "User paused the Super graph from the workspace." },
      );
      expect(screen.getByText("Super graph paused.")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByLabelText("Retry Super command cmd-blocked"));
    await waitFor(() => {
      expect(retrySuperMultiAgentCommandMock).toHaveBeenCalledWith("smar-phase-25", "cmd-blocked");
      expect(screen.getByText("Retry candidate is safe to replay.")).toBeInTheDocument();
    });
  });

  it("renders partial forge_irb_v2 annotations without crashing", () => {
    render(
      <WorkspaceStateProvider>
        <MessageRenderer
          message={assistantMessage}
          parts={[]}
          annotations={[
            {
              schema: "forge_irb_v2",
              irb_id: "irb-partial",
              status: "blocked",
              title: "Approve file write",
              blocks: [
                { block_id: "approval", block_type: "tool_approval", label: "Approval", tools: [{ tool_id: "write_file", label: "write_file", risk: "medium", reason: "Writes to disk", required: true, status: "pending" }] },
              ],
              governance: { requires_approval: true },
            },
          ]}
        />
      </WorkspaceStateProvider>,
    );

    expect(screen.getByText("Approve file write")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Approve & continue/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Deny & stop/i })).toBeInTheDocument();
  });

  it("sanitizes malformed nested forge_irb_v2 arrays before rendering", () => {
    render(
      <WorkspaceStateProvider>
        <MessageRenderer
          message={assistantMessage}
          parts={[]}
          annotations={[
            {
              schema: "forge_irb_v2",
              irb_id: "irb-malformed-nested",
              status: "waiting",
              title: "Resilient controls",
              blocks: [
                { block_id: "resources", block_type: "resource", label: "Resources", resource_ids: "file-a" },
                { block_id: "route", block_type: "choose", label: "Route", options: "local" },
                { block_id: "config", block_type: "configuration", label: "Config", fields: "model" },
                { block_id: "approval", block_type: "tool_approval", label: "Approvals", tools: "write_file" },
                { block_id: "truth", block_type: "action_truth", label: "Truth", states: "verified" },
              ],
            },
          ]}
        />
      </WorkspaceStateProvider>,
    );

    expect(screen.getByText("Resilient controls")).toBeInTheDocument();
    expect(screen.getByText("No resources attached.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Submit & continue/i })).toBeInTheDocument();
  });

  it("can render historical forge_irb_v2 annotations as compact transcript summaries", () => {
    render(
      <WorkspaceStateProvider>
        <MessageRenderer
          message={assistantMessage}
          parts={[]}
          defaultIrbExpanded={false}
          annotations={[
            {
              schema: "forge_irb_v2",
              irb_id: "irb-historical",
              status: "waiting",
              title: "Choose how Forge continues",
              blocks: [
                { block_id: "route", block_type: "choose", label: "Route", options: [{ option_id: "a", label: "A", value: "a" }] },
              ],
              actions: [
                {
                  action_id: "submit",
                  action_type: "submit_and_continue",
                  label: "Submit & continue",
                  primary: true,
                },
              ],
            },
          ]}
        />
      </WorkspaceStateProvider>,
    );

    expect(screen.getByText("Choose how Forge continues")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Details/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Submit & continue/i })).not.toBeInTheDocument();
  });

  it("deduplicates repeated forge_irb_v2 annotations with the same id", () => {
    const repeatedIrb = {
      schema: "forge_irb_v2",
      irb_id: "irb-repeated",
      status: "waiting",
      title: "Forge Continued",
      blocks: [
        { block_id: "toggle", block_type: "toggle", label: "Auto-run" },
      ],
    };

    render(
      <WorkspaceStateProvider>
        <MessageRenderer
          message={assistantMessage}
          parts={[]}
          defaultIrbExpanded={false}
          annotations={[repeatedIrb, { ...repeatedIrb }]}
        />
      </WorkspaceStateProvider>,
    );

    expect(screen.getAllByText("Forge Continued")).toHaveLength(1);
    expect(screen.getAllByRole("button", { name: /Details/i })).toHaveLength(1);
  });

  it("renders structured markdown with headings, lists, tables, bold styling, and code", () => {
    const markdownContent = [
      "### Project Structure",
      "",
      "Here are the files:",
      "- **backend**: Python server",
      "- **frontend**: Next.js app",
      "",
      "| Component | Tech | Status |",
      "| --- | --- | --- |",
      "| Fora | Next.js 15 | Active |",
      "| Forge | Python 3.12 | Active |",
      "",
      "Run `npm test` to verify.",
    ].join("\n");

    render(
      <WorkspaceStateProvider>
        <MessageRenderer
          message={assistantMessage}
          parts={[
            {
              ...textPartBase,
              id: "part-md",
              type: "text",
              text: markdownContent,
            },
          ]}
        />
      </WorkspaceStateProvider>,
    );

    expect(screen.getByRole("heading", { level: 3, name: "Project Structure" })).toBeInTheDocument();
    expect(screen.getByText("backend")).toBeInTheDocument();
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getByText("Fora")).toBeInTheDocument();
    expect(screen.getByText("Next.js 15")).toBeInTheDocument();
    expect(screen.getByText("npm test")).toBeInTheDocument();
  });

  it("renders LaTeX math formulas with unescaped ampersands inside text blocks without KaTeX error", () => {
    const mathContent = [
      "Here is the system pipeline:",
      "$$\\text{Design with \\textbf{Figma}} \\longrightarrow \\text{Track & Build in \\textbf{Linear}} \\longrightarrow \\text{Monitor Live Health via \\textbf{Sentry}}$$",
      "",
      "And inline formula: \\( E = mc^2 \\) with currency pricing $100 and $200.",
    ].join("\n");

    const { container } = render(
      <WorkspaceStateProvider>
        <MessageRenderer
          message={assistantMessage}
          parts={[
            {
              ...textPartBase,
              id: "part-math",
              type: "text",
              text: mathContent,
            },
          ]}
        />
      </WorkspaceStateProvider>,
    );

    // KaTeX renders .katex spans
    const katexElements = container.querySelectorAll(".katex");
    expect(katexElements.length).toBeGreaterThan(0);

    // Should not render .katex-error
    const errorElements = container.querySelectorAll(".katex-error");
    expect(errorElements.length).toBe(0);

    // Content should be present inside rendered output
    expect(screen.getAllByText(/Design/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Figma/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Linear/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Sentry/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/\$100 and \$200/i)).toBeInTheDocument();
  });

  it("renders wide markdown tables, code, and display math with responsive overflow wrapper constraints", () => {
    const wideContent = [
      "Here is the cost breakdown for your setup:",
      "",
      "| ITEM & SPEC | CATEGORY | UNIT PRICE | QUANTITY | COST (INR) |",
      "| --- | --- | --- | --- | --- |",
      "| Studio Display (27-inch 5K Retina, Nano-texture) | Monitor | 189900 | 2 | 379800 |",
      "| Ergonomic Standing Desk Setup | Furniture | 45000 | 1 | 45000 |",
      "",
      "And the revenue projection formula:",
      "$$\\text{ARR} = \\text{Lead Volume} \\times \\text{Conservative Close Rate} \\times \\text{ACV}$$",
      "",
      "```bash",
      "python harness/fora/scripts/dev.py --port 8317 --host 127.0.0.1 --model gemini-3.7-flash",
      "```",
    ].join("\n");

    const { container } = render(
      <WorkspaceStateProvider>
        <MessageRenderer
          message={assistantMessage}
          parts={[
            {
              ...textPartBase,
              id: "part-wide",
              type: "text",
              text: wideContent,
            },
          ]}
        />
      </WorkspaceStateProvider>,
    );

    // Root message renderer container has min-w-0 max-w-full w-full
    const rootContainer = container.firstElementChild as HTMLElement;
    expect(rootContainer).toHaveClass("w-full");
    expect(rootContainer).toHaveClass("min-w-0");
    expect(rootContainer).toHaveClass("max-w-full");

    // Part text container has min-w-0 max-w-full w-full
    const partText = container.querySelector(".part-text") as HTMLElement;
    expect(partText).toHaveClass("w-full");
    expect(partText).toHaveClass("min-w-0");
    expect(partText).toHaveClass("max-w-full");

    // Markdown text container has min-w-0 max-w-full w-full
    const markdownContainer = container.querySelector(".chat-msg__markdown") as HTMLElement;
    expect(markdownContainer).toHaveClass("w-full");
    expect(markdownContainer).toHaveClass("min-w-0");
    expect(markdownContainer).toHaveClass("max-w-full");

    // Table wrapper has overflow-x-auto, w-full, max-w-full, min-w-0
    const table = container.querySelector("table");
    expect(table).toBeInTheDocument();
    const tableWrapper = table?.parentElement as HTMLElement;
    expect(tableWrapper).toHaveClass("overflow-x-auto");
    expect(tableWrapper).toHaveClass("w-full");
    expect(tableWrapper).toHaveClass("max-w-full");
    expect(tableWrapper).toHaveClass("min-w-0");

    // Table content is intact
    expect(screen.getByText(/ITEM & SPEC/i)).toBeInTheDocument();
    expect(screen.getByText(/COST \(INR\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Studio Display/i)).toBeInTheDocument();

    // KaTeX display math renders without clipping errors
    const katexDisplay = container.querySelector(".katex-display");
    expect(katexDisplay).toBeInTheDocument();
    expect(container.querySelectorAll(".katex-error")).toHaveLength(0);
    expect(screen.getAllByText(/Conservative Close Rate/i).length).toBeGreaterThan(0);

    // Code block wrapper has w-full, max-w-full, min-w-0
    const codeWrapper = container.querySelector(".chat-msg__code");
    expect(codeWrapper).toBeInTheDocument();
    expect(codeWrapper).toHaveClass("w-full");
    expect(codeWrapper).toHaveClass("max-w-full");
    expect(codeWrapper).toHaveClass("min-w-0");
  });
});
