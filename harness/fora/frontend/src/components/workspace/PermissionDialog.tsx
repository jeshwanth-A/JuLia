"use client";

import { useEffect, useState } from "react";
import { useOpenCodeContext } from "@/hooks/OpenCodeProvider";

export function PermissionDialog() {
  const { state, replyPermission } = useOpenCodeContext();
  const [submitting, setSubmitting] = useState<string | null>(null);

  const permission = state.permissions[0] ?? null;

  useEffect(() => {
    if (!permission) {
      return;
    }
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        if (submitting) return;
        setSubmitting(permission.id);
        void replyPermission(permission.id, "reject")
          .catch(() => undefined)
          .finally(() => setSubmitting(null));
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [permission, replyPermission, submitting]);

  if (!permission) {
    return null;
  }

  const handleReply = async (response: "once" | "always" | "reject") => {
    setSubmitting(permission.id);
    try {
      await replyPermission(permission.id, response);
    } catch {
      return;
    } finally {
      setSubmitting(null);
    }
  };

  return (
    <div className="permission-dialog-overlay" role="dialog" aria-modal="true" aria-labelledby="permission-dialog-title">
      <div className="permission-dialog-card" onClick={(event) => event.stopPropagation()}>
        <div className="permission-dialog-head">
          <div className="permission-dialog-icon" aria-hidden="true">
            !
          </div>
          <div className="permission-dialog-heading">
            <h3 id="permission-dialog-title" className="permission-dialog-title">Permission Requested</h3>
            <p className="permission-dialog-subtitle">
              Agent wants to use <strong>{permission.title || permission.type}</strong>
            </p>
          </div>
        </div>

        <div className="permission-dialog-input">
          {JSON.stringify(permission.metadata, null, 2)}
        </div>

        <div className="permission-dialog-actions">
          <button
            className="permission-dialog-btn permission-dialog-btn--deny"
            onClick={() => handleReply("reject")}
            disabled={submitting === permission.id}
          >
            Deny
          </button>
          <button
            className="permission-dialog-btn"
            onClick={() => handleReply("always")}
            disabled={submitting === permission.id}
          >
            Always Allow
          </button>
          <button
            className="permission-dialog-btn permission-dialog-btn--primary"
            autoFocus
            onClick={() => handleReply("once")}
            disabled={submitting === permission.id}
          >
            Allow Once
          </button>
        </div>
      </div>
    </div>
  );
}
