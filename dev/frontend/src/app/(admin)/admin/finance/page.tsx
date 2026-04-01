"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import {
  listDisputes,
  listRefunds,
  manageDispute,
  processRefund,
  runFinanceReconciliation,
  type DisputeManageRequest,
  type RefundProcessRequest,
} from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

interface RefundRecord {
  id: string;
  order_id?: string;
  amount_cents?: number;
  reason?: string;
  status?: string;
  refund_case?: {
    id?: string;
    refund_amount_cents?: number;
    reason?: string;
    status?: string;
  };
  order?: { id?: string };
}

interface DisputeRecord {
  id: string;
  order_id?: string;
  amount_cents?: number;
  status?: string;
  reason?: string;
  dispute_case?: {
    id?: string;
    status?: string;
    amount_cents?: number;
    reason?: string;
  };
}

interface RefundDraft {
  id: string;
  decision: RefundProcessRequest["decision"];
}

interface DisputeDraft {
  id: string;
  action: DisputeManageRequest["action"];
}

function normalizeRefunds(payload: Record<string, unknown>): RefundRecord[] {
  const candidate = payload.items ?? payload.refunds;
  return Array.isArray(candidate) ? (candidate as RefundRecord[]) : [];
}

function normalizeDisputes(payload: Record<string, unknown>): DisputeRecord[] {
  const candidate = payload.items ?? payload.disputes;
  return Array.isArray(candidate) ? (candidate as DisputeRecord[]) : [];
}

function formatMoney(cents: number | undefined): string {
  const value = Number(cents ?? 0);
  return `$${(value / 100).toFixed(2)}`;
}

export default function AdminFinancePage() {
  const [activeTab, setActiveTab] = useState<"refunds" | "disputes" | "reconciliation">("refunds");
  const [refunds, setRefunds] = useState<RefundRecord[]>([]);
  const [disputes, setDisputes] = useState<DisputeRecord[]>([]);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refundDraft, setRefundDraft] = useState<RefundDraft | null>(null);
  const [disputeDraft, setDisputeDraft] = useState<DisputeDraft | null>(null);
  const [actionReason, setActionReason] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [runningReconciliation, setRunningReconciliation] = useState(false);

  const loadFinanceData = useCallback(async (signal?: AbortSignal) => {
    const [refundPayload, disputePayload] = await Promise.all([
      listRefunds(1, 20, null, signal),
      listDisputes(1, 20, null, signal),
    ]);
    setRefunds(normalizeRefunds(refundPayload));
    setDisputes(normalizeDisputes(disputePayload));
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;

    (async () => {
      setLoading(true);
      setError(null);
      try {
        await loadFinanceData(controller.signal);
      } catch (cause) {
        if (mounted && !controller.signal.aborted) {
          setError(getErrorMessage(cause, "Failed to load finance queues."));
        }
      } finally {
        if (mounted && !controller.signal.aborted) {
          setLoading(false);
        }
      }
    })();

    return () => {
      mounted = false;
      controller.abort();
    };
  }, [loadFinanceData]);

  const pendingRefundAmount = useMemo(
    () => refunds.reduce((total, item) => total + Number(item.refund_case?.refund_amount_cents ?? item.amount_cents ?? 0), 0),
    [refunds],
  );
  const openDisputeAmount = useMemo(
    () => disputes.reduce((total, item) => total + Number(item.dispute_case?.amount_cents ?? item.amount_cents ?? 0), 0),
    [disputes],
  );

  const handleRefundDecision = async () => {
    if (!refundDraft) {
      return;
    }
    setBusyId(refundDraft.id);
    setError(null);
    try {
      await processRefund(refundDraft.id, {
        decision: refundDraft.decision,
        reason: actionReason.trim() || undefined,
      });
      toast.success("Refund decision recorded.");
      await loadFinanceData();
    } catch (cause) {
      const message = getErrorMessage(cause, "Failed to process refund.");
      setError(message);
      toast.error(message);
    } finally {
      setBusyId(null);
      setRefundDraft(null);
      setActionReason("");
    }
  };

  const handleDisputeAction = async () => {
    if (!disputeDraft) {
      return;
    }
    setBusyId(disputeDraft.id);
    setError(null);
    try {
      await manageDispute(disputeDraft.id, {
        action: disputeDraft.action,
        reason: actionReason.trim() || undefined,
      });
      toast.success("Dispute action recorded.");
      await loadFinanceData();
    } catch (cause) {
      const message = getErrorMessage(cause, "Failed to update dispute.");
      setError(message);
      toast.error(message);
    } finally {
      setBusyId(null);
      setDisputeDraft(null);
      setActionReason("");
    }
  };

  const handleRunReconciliation = async () => {
    setRunningReconciliation(true);
    setError(null);
    try {
      const response = await runFinanceReconciliation();
      setResult(response);
      toast.success("Finance reconciliation started.");
    } catch (cause) {
      const message = getErrorMessage(cause, "Reconciliation failed.");
      setError(message);
      toast.error(message);
    } finally {
      setRunningReconciliation(false);
    }
  };

  return (
    <section className="route-stack" style={{ gap: 18 }}>
      <section className="route-grid-3">
        <article className="route-card route-stack">
          <span className="route-label">Refund queue</span>
          <h1 className="route-card-title" style={{ fontSize: "2rem", marginBottom: 0 }}>{refunds.length}</h1>
          <p className="route-empty">{formatMoney(pendingRefundAmount)} exposed across pending refund cases.</p>
        </article>
        <article className="route-card route-stack">
          <span className="route-label">Disputes</span>
          <h2 className="route-card-title" style={{ fontSize: "2rem", marginBottom: 0 }}>{disputes.length}</h2>
          <p className="route-empty">{formatMoney(openDisputeAmount)} currently tied up in dispute workflows.</p>
        </article>
        <article className="route-card route-stack">
          <span className="route-label">Ops status</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>{loading ? "Refreshing" : error ? "Blocked" : "Ready"}</h2>
          <p className="route-empty">{error || "Use the tabs below to operate refunds, disputes, and reconciliation."}</p>
        </article>
      </section>

      <section className="route-card route-stack" style={{ padding: 0, overflow: "hidden" }}>
        <div className="route-inline" style={{ gap: 0, borderBottom: "1px solid var(--app-border-subtle)", padding: "0 18px" }}>
          {[
            { id: "refunds", label: "Refund queue" },
            { id: "disputes", label: "Disputes" },
            { id: "reconciliation", label: "Reconciliation" },
          ].map((tab) => {
            const selected = activeTab === tab.id;
            return (
              <button
                className="route-link"
                key={tab.id}
                onClick={() => setActiveTab(tab.id as typeof activeTab)}
                style={{
                  border: "none",
                  borderBottom: selected ? "2px solid var(--app-accent)" : "2px solid transparent",
                  borderRadius: 0,
                  background: "transparent",
                  color: selected ? "var(--app-accent)" : "var(--app-text-muted)",
                  cursor: "pointer",
                  fontWeight: 700,
                  padding: "14px 16px 12px",
                }}
                type="button"
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        <div style={{ padding: 22 }}>
          {activeTab === "refunds" ? (
            loading ? (
              <div className="ops-empty-panel">Loading refunds...</div>
            ) : refunds.length === 0 ? (
              <div className="ops-empty-panel">No pending refunds.</div>
            ) : (
              <div style={{ overflowX: "auto" }}>
                <table className="ops-table">
                  <thead>
                    <tr>
                      <th>Order</th>
                      <th>Amount</th>
                      <th>Reason</th>
                      <th>Status</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {refunds.map((refund) => {
                      const refundCaseId = refund.refund_case?.id || refund.id;
                      const rowBusy = busyId === refundCaseId;
                      return (
                        <tr key={refundCaseId}>
                          <td>{refund.order?.id || refund.order_id || "Unknown order"}</td>
                          <td>{formatMoney(refund.refund_case?.refund_amount_cents ?? refund.amount_cents)}</td>
                          <td><span className="route-empty">{refund.refund_case?.reason ?? refund.reason ?? "No reason provided."}</span></td>
                          <td><span className="route-chip">{refund.refund_case?.status ?? refund.status ?? "pending"}</span></td>
                          <td>
                            <div className="route-inline">
                              {(["approve", "deny"] as const).map((decision) => (
                                <button
                                  className="route-btn route-btn--secondary route-btn--small"
                                  disabled={rowBusy}
                                  key={decision}
                                  onClick={() => {
                                    setRefundDraft({ id: refundCaseId, decision });
                                    setActionReason("");
                                  }}
                                  type="button"
                                >
                                  {decision === "approve" ? "Approve" : "Deny"}
                                </button>
                              ))}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )
          ) : null}

          {activeTab === "disputes" ? (
            loading ? (
              <div className="ops-empty-panel">Loading disputes...</div>
            ) : disputes.length === 0 ? (
              <div className="ops-empty-panel">No active disputes.</div>
            ) : (
              <div style={{ overflowX: "auto" }}>
                <table className="ops-table">
                  <thead>
                    <tr>
                      <th>Dispute</th>
                      <th>Amount</th>
                      <th>Reason</th>
                      <th>Status</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {disputes.map((dispute) => {
                      const disputeId = dispute.dispute_case?.id || dispute.id;
                      const rowBusy = busyId === disputeId;
                      return (
                        <tr key={disputeId}>
                          <td>{dispute.order_id || dispute.id}</td>
                          <td>{formatMoney(dispute.dispute_case?.amount_cents ?? dispute.amount_cents)}</td>
                          <td><span className="route-empty">{dispute.dispute_case?.reason ?? dispute.reason ?? "No reason provided."}</span></td>
                          <td><span className="route-chip">{dispute.dispute_case?.status ?? dispute.status ?? "open"}</span></td>
                          <td>
                            <div className="route-inline">
                              {([
                                { id: "submit_evidence", label: "Evidence" },
                                { id: "resolve_won", label: "Won" },
                                { id: "resolve_lost", label: "Lost" },
                              ] as const).map((action) => (
                                <button
                                  className="route-btn route-btn--secondary route-btn--small"
                                  disabled={rowBusy}
                                  key={action.id}
                                  onClick={() => {
                                    setDisputeDraft({ id: disputeId, action: action.id });
                                    setActionReason("");
                                  }}
                                  type="button"
                                >
                                  {action.label}
                                </button>
                              ))}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )
          ) : null}

          {activeTab === "reconciliation" ? (
            <div className="route-grid-2">
              <article className="route-card route-stack">
                <span className="route-label">Finance job</span>
                <h2 className="route-card-title" style={{ marginBottom: 0 }}>Run reconciliation</h2>
                <p className="route-copy">
                  Trigger a reconciliation pass to compare payment-provider truth with local order, payout, and entitlement records.
                </p>
                <div className="route-inline">
                  <button
                    className="route-btn route-btn--primary"
                    disabled={runningReconciliation}
                    onClick={() => void handleRunReconciliation()}
                    type="button"
                  >
                    {runningReconciliation ? "Running..." : "Trigger reconciliation"}
                  </button>
                </div>
              </article>

              <article className="route-card route-stack">
                <span className="route-label">Result payload</span>
                <h2 className="route-card-title" style={{ marginBottom: 0 }}>{result ? "Latest run" : "No run yet"}</h2>
                {result ? (
                  <pre
                    className="app-border"
                    style={{
                      margin: 0,
                      padding: 16,
                      borderRadius: 0,
                      overflowX: "auto",
                      background: "var(--app-bg-inset)",
                      whiteSpace: "pre-wrap",
                    }}
                  >
                    {JSON.stringify(result, null, 2)}
                  </pre>
                ) : (
                  <div className="ops-empty-panel">The backend response from the next reconciliation run will appear here.</div>
                )}
              </article>
            </div>
          ) : null}
        </div>
      </section>

      <ConfirmDialog
        cancelLabel="Cancel"
        confirmLabel={refundDraft?.decision === "approve" ? "Approve refund" : "Deny refund"}
        description={`This will ${refundDraft?.decision === "approve" ? "approve" : "deny"} the selected refund case and store the note below.`}
        isPending={busyId === refundDraft?.id}
        onCancel={() => {
          setRefundDraft(null);
          setActionReason("");
        }}
        onConfirm={() => void handleRefundDecision()}
        open={refundDraft !== null}
        title={refundDraft?.decision === "approve" ? "Approve refund" : "Deny refund"}
        tone={refundDraft?.decision === "deny" ? "danger" : "default"}
      >
        <label className="route-field">
          <span className="route-label">Operator note</span>
          <textarea
            className="route-input"
            onChange={(event) => setActionReason(event.target.value)}
            placeholder="Optional context for buyer support and finance history."
            rows={4}
            value={actionReason}
          />
        </label>
      </ConfirmDialog>

      <ConfirmDialog
        cancelLabel="Cancel"
        confirmLabel={disputeDraft?.action === "submit_evidence" ? "Submit evidence" : disputeDraft?.action === "resolve_won" ? "Mark won" : "Mark lost"}
        description={`This will update the selected dispute case and store the note below.`}
        isPending={busyId === disputeDraft?.id}
        onCancel={() => {
          setDisputeDraft(null);
          setActionReason("");
        }}
        onConfirm={() => void handleDisputeAction()}
        open={disputeDraft !== null}
        title={disputeDraft?.action === "submit_evidence" ? "Submit dispute evidence" : disputeDraft?.action === "resolve_won" ? "Resolve dispute as won" : "Resolve dispute as lost"}
        tone={disputeDraft?.action === "resolve_lost" ? "danger" : "default"}
      >
        <label className="route-field">
          <span className="route-label">Operator note</span>
          <textarea
            className="route-input"
            onChange={(event) => setActionReason(event.target.value)}
            placeholder="Required context for finance audit and payment-provider history."
            rows={4}
            value={actionReason}
          />
        </label>
      </ConfirmDialog>
    </section>
  );
}
