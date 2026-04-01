"use client";

import { useState } from "react";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { manageSeller, type SellerManageRequest } from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

interface SellerActionDraft {
  sellerId: string;
  action: SellerManageRequest["action"];
}

function getActionTitle(action: SellerManageRequest["action"]): string {
  if (action === "approve") return "Approve seller";
  if (action === "suspend") return "Suspend seller";
  return "Reinstate seller";
}

export default function AdminSellersPage() {
  const [sellerId, setSellerId] = useState("");
  const [result, setResult] = useState<unknown>(null);
  const [error, setError] = useState<string | null>(null);
  const [actionDraft, setActionDraft] = useState<SellerActionDraft | null>(null);
  const [reason, setReason] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleRequestAction = (action: SellerManageRequest["action"]) => {
    const trimmedSellerId = sellerId.trim();
    if (!trimmedSellerId) {
      setError("Enter a seller ID before applying an action.");
      return;
    }
    setError(null);
    setReason("");
    setActionDraft({ sellerId: trimmedSellerId, action });
  };

  const handleConfirmAction = async () => {
    if (!actionDraft) {
      return;
    }

    setIsSubmitting(true);
    setError(null);
    try {
      const response = await manageSeller(actionDraft.sellerId, {
        action: actionDraft.action,
        reason: reason.trim() || undefined,
      });
      setResult(response);
      toast.success("Seller action completed.");
      setActionDraft(null);
      setReason("");
    } catch (cause) {
      const message = getErrorMessage(cause, "Seller action failed.");
      setError(message);
      toast.error(message);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <section className="route-stack" style={{ gap: 18 }}>
      <section className="route-grid-3">
        <article className="route-card route-stack">
          <span className="route-label">Seller controls</span>
          <h1 className="route-card-title" style={{ marginBottom: 0 }}>Trust operations</h1>
          <p className="route-empty">Approve, suspend, or reinstate creators with a stored operator reason.</p>
        </article>
        <article className="route-card route-stack">
          <span className="route-label">Current target</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>{sellerId.trim() || "No seller selected"}</h2>
          <p className="route-empty">Paste a concrete seller ID before running an account action.</p>
        </article>
        <article className="route-card route-stack">
          <span className="route-label">Latest response</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>{result ? "Action recorded" : "Idle"}</h2>
          <p className="route-empty">{error || "The backend response will appear below for operator verification."}</p>
        </article>
      </section>

      <section className="route-grid-2">
        <article className="route-card route-stack">
          <span className="route-label">Seller lookup</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>Target seller</h2>
          <label className="route-field">
            <span className="route-label">Seller ID</span>
            <input
              className="route-input"
              onChange={(event) => setSellerId(event.target.value)}
              placeholder="seller_12345"
              value={sellerId}
            />
          </label>
          <p className="route-copy">
            Use the platform seller ID. These actions should be reserved for trust, payout, or compliance operations.
          </p>
          <div className="route-inline">
            <button className="route-btn route-btn--primary route-btn--small" onClick={() => handleRequestAction("approve")} type="button">
              Approve
            </button>
            <button className="route-btn route-btn--secondary route-btn--small" onClick={() => handleRequestAction("suspend")} type="button">
              Suspend
            </button>
            <button className="route-btn route-btn--secondary route-btn--small" onClick={() => handleRequestAction("reinstate")} type="button">
              Reinstate
            </button>
          </div>
        </article>

        <article className="route-card route-stack">
          <span className="route-label">Backend response</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>Result payload</h2>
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
            <div className="ops-empty-panel">Run a seller action to inspect the exact response payload here.</div>
          )}
        </article>
      </section>

      <ConfirmDialog
        cancelLabel="Cancel"
        confirmLabel={actionDraft ? getActionTitle(actionDraft.action) : "Confirm"}
        description={`This action will target ${actionDraft?.sellerId ?? "the selected seller"} and store the note below with the operation.`}
        isPending={isSubmitting}
        onCancel={() => {
          setActionDraft(null);
          setReason("");
        }}
        onConfirm={() => void handleConfirmAction()}
        open={actionDraft !== null}
        title={actionDraft ? getActionTitle(actionDraft.action) : "Seller action"}
        tone={actionDraft?.action === "suspend" ? "danger" : "default"}
      >
        <label className="route-field">
          <span className="route-label">Operator note</span>
          <textarea
            className="route-input"
            onChange={(event) => setReason(event.target.value)}
            placeholder="Optional reason for audit and trust review."
            rows={4}
            value={reason}
          />
        </label>
      </ConfirmDialog>
    </section>
  );
}
