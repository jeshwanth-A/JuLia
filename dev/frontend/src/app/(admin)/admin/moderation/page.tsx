"use client";

import { useCallback, useEffect, useState } from "react";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { listReviewReports, moderateReview, type ReviewModerationRequest } from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

interface ModerationReport {
  id?: string;
  review_id: string;
  reporter_id?: string;
  content?: string;
  status?: string;
}

interface ActionDraft {
  reviewId: string;
  action: ReviewModerationRequest["action"];
}

function normalizeReports(payload: Record<string, unknown>): ModerationReport[] {
  const candidate = payload.items ?? payload.reports;
  return Array.isArray(candidate) ? (candidate as ModerationReport[]) : [];
}

function getActionTitle(action: ReviewModerationRequest["action"]): string {
  if (action === "hide") return "Take down review";
  if (action === "restore") return "Restore review";
  return "Dismiss report";
}

export default function AdminModerationPage() {
  const [reports, setReports] = useState<ModerationReport[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionDraft, setActionDraft] = useState<ActionDraft | null>(null);
  const [actionReason, setActionReason] = useState("");
  const [busyReviewId, setBusyReviewId] = useState<string | null>(null);

  const loadReports = useCallback(async (signal?: AbortSignal) => {
    const response = await listReviewReports(1, 20, null, signal);
    setReports(normalizeReports(response));
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;

    (async () => {
      setLoading(true);
      setError(null);
      try {
        await loadReports(controller.signal);
      } catch (cause) {
        if (mounted && !controller.signal.aborted) {
          setError(getErrorMessage(cause, "Failed to load review reports."));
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
  }, [loadReports]);

  const handleModerationAction = async () => {
    if (!actionDraft) {
      return;
    }

    setBusyReviewId(actionDraft.reviewId);
    setError(null);
    try {
      await moderateReview(actionDraft.reviewId, {
        action: actionDraft.action,
        reason: actionReason.trim() || undefined,
      });
      toast.success("Moderation action saved.");
      await loadReports();
    } catch (cause) {
      const message = getErrorMessage(cause, "Failed to apply moderation action.");
      setError(message);
      toast.error(message);
    } finally {
      setBusyReviewId(null);
      setActionDraft(null);
      setActionReason("");
    }
  };

  return (
    <section className="route-stack" style={{ gap: 18 }}>
      <section className="route-grid-3">
        <article className="route-card route-stack">
          <span className="route-label">Reports</span>
          <h1 className="route-card-title" style={{ fontSize: "2rem", marginBottom: 0 }}>{reports.length}</h1>
          <p className="route-empty">Review abuse or moderation reports waiting on a human decision.</p>
        </article>
        <article className="route-card route-stack">
          <span className="route-label">Action model</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>Structured moderation</h2>
          <p className="route-empty">Every action now captures an operator note instead of using browser alerts.</p>
        </article>
        <article className="route-card route-stack">
          <span className="route-label">Queue health</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>{loading ? "Refreshing" : error ? "Blocked" : "Ready"}</h2>
          <p className="route-empty">{error || "Load a report, choose an action, and attach context for audit."}</p>
        </article>
      </section>

      <section className="route-card route-stack">
        <div className="route-stack" style={{ gap: 6 }}>
          <span className="route-label">Moderation queue</span>
          <h2 className="route-card-title" style={{ marginBottom: 0 }}>Review abuse reports</h2>
          <p className="route-copy" style={{ margin: 0 }}>
            Hide abusive reviews, restore content if the report is invalid, or dismiss noise while leaving the content live.
          </p>
        </div>

        {loading ? (
          <div className="ops-empty-panel">Loading review reports...</div>
        ) : reports.length === 0 ? (
          <div className="ops-empty-panel">No pending review reports.</div>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table className="ops-table">
              <thead>
                <tr>
                  <th>Review</th>
                  <th>Reporter</th>
                  <th>Content</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {reports.map((report, index) => {
                  const rowId = report.id || `${report.review_id}-${index}`;
                  const rowBusy = busyReviewId === report.review_id;
                  return (
                    <tr key={rowId}>
                      <td>
                        <div className="route-stack" style={{ gap: 4 }}>
                          <strong>{report.review_id}</strong>
                          <span className="route-empty">{report.id || "Generated report id"}</span>
                        </div>
                      </td>
                      <td>{report.reporter_id || "Unknown reporter"}</td>
                      <td>
                        <span className="route-empty">{report.content || "No content excerpt supplied."}</span>
                      </td>
                      <td>
                        <span className="route-chip">{report.status || "open"}</span>
                      </td>
                      <td>
                        <div className="route-inline">
                          {(["hide", "dismiss"] as const).map((action) => (
                            <button
                              className="route-btn route-btn--secondary route-btn--small"
                              disabled={rowBusy}
                              key={action}
                              onClick={() => {
                                setActionDraft({ reviewId: report.review_id, action });
                                setActionReason("");
                              }}
                              type="button"
                            >
                              {action === "hide" ? "Take down" : "Dismiss"}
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
        )}
      </section>

      <ConfirmDialog
        cancelLabel="Cancel"
        confirmLabel={actionDraft ? getActionTitle(actionDraft.action) : "Confirm"}
        description={`This action will apply to review ${actionDraft?.reviewId ?? "the selected review"} and store the note below.`}
        isPending={busyReviewId === actionDraft?.reviewId}
        onCancel={() => {
          setActionDraft(null);
          setActionReason("");
        }}
        onConfirm={() => void handleModerationAction()}
        open={actionDraft !== null}
        title={actionDraft ? getActionTitle(actionDraft.action) : "Moderation action"}
        tone={actionDraft?.action === "hide" ? "danger" : "default"}
      >
        <label className="route-field">
          <span className="route-label">Operator note</span>
          <textarea
            className="route-input"
            onChange={(event) => setActionReason(event.target.value)}
            placeholder="Optional detail for moderation history."
            rows={4}
            value={actionReason}
          />
        </label>
      </ConfirmDialog>
    </section>
  );
}
