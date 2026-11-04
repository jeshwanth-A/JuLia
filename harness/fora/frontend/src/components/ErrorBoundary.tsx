"use client";

import { Component, type ErrorInfo, type ReactNode } from "react";

interface ErrorBoundaryProps {
  children: ReactNode;
  fallbackTitle?: string;
  fallbackDescription?: string;
}

interface ErrorBoundaryState {
  hasError: boolean;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false };

  static getDerivedStateFromError(): ErrorBoundaryState {
    return { hasError: true };
  }

  componentDidCatch(error: unknown, info: ErrorInfo): void {
    console.error("Error boundary caught render failure", error, info);
  }

  private handleRetry = () => {
    this.setState({ hasError: false });
  };

  render() {
    if (this.state.hasError) {
      return (
        <div
          role="alert"
          className="misc3-error-fallback"
          style={{
            display: "grid",
            gap: 8,
            borderRadius: 8,
            border: "1px solid var(--app-border)",
            background: "var(--app-surface-muted)",
            padding: 14,
            color: "var(--app-text)",
          }}
        >
          <strong>{this.props.fallbackTitle ?? "Something went wrong."}</strong>
          <span style={{ color: "var(--app-text-muted)", fontSize: 13 }}>
            {this.props.fallbackDescription ?? "This panel crashed unexpectedly."}
          </span>
          <button
            className="route-btn route-btn--secondary route-btn--small"
            onClick={this.handleRetry}
            type="button"
            style={{ width: "fit-content" }}
          >
            Retry
          </button>
        </div>
      );
    }

    return this.props.children;
  }
}

