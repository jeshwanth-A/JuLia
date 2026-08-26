"use client";

interface ParamSuggestionCardProps {
  parameterName: string;
  previousValue: number;
  proposedValue: number;
  pending?: boolean;
  onApply: () => void;
  onAdjust: () => void;
}

function formatValue(value: number): string {
  if (!Number.isFinite(value)) {
    return "n/a";
  }
  return value.toFixed(3);
}

export function ParamSuggestionCard({
  parameterName,
  previousValue,
  proposedValue,
  pending = false,
  onApply,
  onAdjust,
}: ParamSuggestionCardProps) {
  return (
    <article className="ui-block-card" style={{ background: "rgba(99, 102, 241, 0.08)" }}>
      <h4 className="ui-block-title">Parameter Suggestion</h4>
      <p className="mt-1 text-xs app-muted">
        {parameterName}: {formatValue(previousValue)} → {formatValue(proposedValue)}
      </p>
      <div className="ui-actions">
        <button
          className="route-btn route-btn--small route-btn--primary"
          disabled={pending}
          onClick={onApply}
          type="button"
        >
          {pending ? "Applying..." : "Apply"}
        </button>
        <button
          className="route-btn route-btn--small route-btn--secondary"
          disabled={pending}
          onClick={onAdjust}
          type="button"
        >
          Adjust
        </button>
      </div>
    </article>
  );
}
