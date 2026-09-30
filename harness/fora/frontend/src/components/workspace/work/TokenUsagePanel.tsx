"use client";

import { Brain, Cpu, Layers, Sparkles } from "lucide-react";
import {
  formatTokenCount,
  formatTokenPercent,
  hasRecordedTokens,
  modelLabel,
  modelTokenRows,
  nodeTokenRows,
  totalTokens,
  type LetterRuntime,
  type TokenUsageRow,
} from "./letterRuntime";

type Props = {
  runtime: LetterRuntime;
  selectedId: string | null;
  onSelect: (nodeId: string) => void;
};

function UsageList({
  rows,
  empty,
  kind,
  selectedId,
  onSelect,
  total,
}: {
  rows: TokenUsageRow[];
  empty: string;
  kind: "node" | "model";
  selectedId: string | null;
  onSelect?: (id: string) => void;
  total: number;
}) {
  if (rows.length === 0) {
    return <p className="token-usage-panel__empty">{empty}</p>;
  }
  return (
    <ol className="token-usage-panel__list">
      {rows.map((row) => {
        const selected = kind === "node" && selectedId === row.id;
        const label = kind === "node" ? row.id : row.label;
        const meta = kind === "node" ? modelLabel(row.model) : null;
        const share = `${formatTokenCount(row.tokens)} · ${formatTokenPercent(row.tokens, total)}`;
        const body = (
          <>
            <div className="token-usage-row__top">
              <span className="token-usage-row__id">
                {kind === "node" ? (
                  <span className="token-usage-row__node-tag font-mono">{label}</span>
                ) : (
                  <span className="token-usage-row__model-tag">{label}</span>
                )}
              </span>
              <span className="token-usage-row__share text-right tabular-nums">{share}</span>
            </div>
            {meta || (row.label && kind === "node" && row.label !== row.id) ? (
              <div className="token-usage-row__meta-row">
                {meta ? <span className="token-usage-row__meta">{meta}</span> : null}
                {row.label && kind === "node" && row.label !== row.id ? (
                  <span className="token-usage-row__meta token-usage-row__meta--desc">{row.label}</span>
                ) : null}
              </div>
            ) : null}
            <div className="token-usage-row__track" aria-hidden="true">
              <div
                className={`token-usage-row__bar token-usage-row__bar--${kind}`}
                style={{ width: `${Math.max(row.percent, 2)}%` }}
              />
            </div>
          </>
        );
        return (
          <li key={row.id}>
            {onSelect ? (
              <button
                aria-pressed={selected}
                className={`token-usage-row${selected ? " token-usage-row--selected" : ""} focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]`}
                onClick={() => onSelect(row.id)}
                type="button"
              >
                {body}
              </button>
            ) : (
              <div className="token-usage-row token-usage-row--static">{body}</div>
            )}
          </li>
        );
      })}
    </ol>
  );
}

export function TokenUsagePanel({ runtime, selectedId, onSelect }: Props) {
  const total = totalTokens(runtime);
  const nodes = nodeTokenRows(runtime);
  const models = modelTokenRows(runtime);
  const recorded = hasRecordedTokens(runtime);

  return (
    <div aria-label="Token usage" className="token-usage-panel" role="region">
      <header className="token-usage-panel__header">
        <div className="token-usage-panel__header-top">
          <div className="token-usage-panel__title-group">
            <Cpu aria-hidden="true" size={16} className="token-usage-panel__title-icon" />
            <h3>token usage</h3>
          </div>
          {recorded ? (
            <span className="token-usage-panel__total-pill tabular-nums">
              <Sparkles aria-hidden="true" size={12} />
              {formatTokenCount(total)} total tokens
            </span>
          ) : null}
        </div>
        <p>
          {recorded
            ? `${formatTokenCount(total)} tokens in this tree`
            : "No recorded token usage. Old sessions cannot be backfilled; new pulses store counts."}
        </p>
      </header>
      {recorded ? (
        <div className="token-usage-panel__columns">
          <section className="token-usage-panel__section">
            <div className="token-usage-panel__section-header">
              <Layers aria-hidden="true" size={13} />
              <h4>nodes</h4>
              <span className="token-usage-panel__section-count tabular-nums">{nodes.length}</span>
            </div>
            <UsageList
              empty="No node has used tokens yet."
              kind="node"
              onSelect={onSelect}
              rows={nodes}
              selectedId={selectedId}
              total={total}
            />
          </section>
          <section className="token-usage-panel__section">
            <div className="token-usage-panel__section-header">
              <Brain aria-hidden="true" size={13} />
              <h4>models</h4>
              <span className="token-usage-panel__section-count tabular-nums">{models.length}</span>
            </div>
            <UsageList
              empty="No model has used tokens yet."
              kind="model"
              rows={models}
              selectedId={null}
              total={total}
            />
          </section>
        </div>
      ) : null}
    </div>
  );
}
