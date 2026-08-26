"use client";

import { useState } from "react";
import { useOpenCodeContext } from "@/hooks/OpenCodeProvider";

export function PermissionDialog() {
  const { state, replyPermission } = useOpenCodeContext();
  const [submitting, setSubmitting] = useState<string | null>(null);

  if (state.permissions.length === 0) {
    return null;
  }

  const permission = state.permissions[0];
  
  const handleReply = async (response: "once" | "always" | "reject") => {
    setSubmitting(permission.id);
    try {
      await replyPermission(permission.id, response);
    } finally {
      setSubmitting(null);
    }
  };

  return (
    <div className="permission-dialog-overlay" style={{
      position: "fixed",
      inset: 0,
      background: "rgba(2, 6, 23, 0.66)",
      display: "flex",
      alignItems: "center",
      justifyContent: "center",
      zIndex: 9999
    }}>
      <div className="permission-dialog-card" style={{
        background: "var(--app-surface)",
        borderRadius: 0,
        padding: "24px",
        maxWidth: "480px",
        width: "90%",
        boxShadow: "var(--app-shadow-overlay)",
        border: "1px solid var(--app-border-strong, var(--app-border))"
      }}>
        <div style={{ display: "flex", gap: "12px", alignItems: "center", marginBottom: "16px" }}>
          <div style={{
            background: "var(--app-accent-subtle)",
            color: "var(--app-accent)",
            width: "40px", height: "40px",
            borderRadius: 0,
            display: "flex", alignItems: "center", justifyContent: "center",
            fontSize: "20px"
          }}>
            🛡️
          </div>
          <div>
            <h3 style={{ margin: 0, fontSize: "1.1rem" }}>Permission Requested</h3>
            <p style={{ margin: 0, color: "var(--app-foreground-muted)", fontSize: "0.9rem" }}>
              Agent wants to use <strong>{permission.title || permission.type}</strong>
            </p>
          </div>
        </div>

        <div className="permission-dialog-input" style={{
          background: "var(--app-surface-raised)",
          padding: "12px",
          borderRadius: 0,
          fontFamily: "monospace",
          fontSize: "0.85rem",
          maxHeight: "200px",
          overflowY: "auto",
          marginBottom: "24px",
          border: "1px solid var(--app-border)"
        }}>
          {JSON.stringify(permission.metadata, null, 2)}
        </div>

        <div style={{ display: "flex", gap: "12px", justifyContent: "flex-end" }}>
          <button
            onClick={() => handleReply("reject")}
            disabled={submitting === permission.id}
            style={{
              padding: "8px 16px", borderRadius: 0, border: "1px solid var(--app-border)",
              background: "var(--app-surface-raised)", color: "var(--app-error)", cursor: "pointer", fontWeight: 500
            }}
          >
            Deny
          </button>
          <button
            onClick={() => handleReply("always")}
            disabled={submitting === permission.id}
            style={{
              padding: "8px 16px", borderRadius: 0, border: "1px solid var(--app-border)",
              background: "var(--app-surface-raised)", cursor: "pointer", fontWeight: 500
            }}
          >
            Always Allow
          </button>
          <button
            onClick={() => handleReply("once")}
            disabled={submitting === permission.id}
            style={{
              padding: "8px 16px", borderRadius: 0, border: "none",
              background: "var(--app-accent)", color: "#fff", cursor: "pointer", fontWeight: 500
            }}
          >
            Allow Once
          </button>
        </div>
      </div>
    </div>
  );
}
