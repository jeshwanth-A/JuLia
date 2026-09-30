"use client";

import { useState } from "react";
import { Check, Copy, Cpu, Mail, Wrench, X, Zap } from "lucide-react";

import {
  formatNodeTokenShare,
  formatTokenCount,
  nodeTokens,
  totalTokens,
  trafficFor,
  type LetterRuntime,
} from "./letterRuntime";

type Props = {
  runtime: LetterRuntime;
  nodeId: string | null;
  onClose?: () => void;
};

function factValue(value: string | null | undefined): string {
  return String(value ?? "").trim();
}

export function LetterNodePanel({ runtime, nodeId, onClose }: Props) {
  const [copiedText, setCopiedText] = useState<string | null>(null);

  const node = runtime.nodes.find((item) => item.id === nodeId) ?? null;
  if (!node) {
    return <p className="letter-node-panel__empty">Select a node to see mail and events.</p>;
  }

  const handleCopy = (text: string, id: string) => {
    void navigator.clipboard.writeText(text);
    setCopiedText(id);
    setTimeout(() => setCopiedText(null), 1500);
  };

  const traffic = trafficFor(runtime, node.id);
  const treeTotal = totalTokens(runtime);
  const used = nodeTokens(node);
  const rawFacts: Array<[string, string]> = [
    ["id", node.id],
    ["role", node.role],
    ["status", node.status],
    ["heading", factValue(node.heading)],
    ["summary", factValue(node.summary)],
    ["model", factValue(node.model_token)],
    ["thinking", factValue(node.thinking)],
    ["boss", factValue(node.boss_id)],
    ["tokens", used || treeTotal ? formatNodeTokenShare(node, treeTotal) : ""],
    ["input", used ? formatTokenCount(node.input_tokens || 0) : ""],
    ["output", used ? formatTokenCount(node.output_tokens || 0) : ""],
  ];
  const facts = rawFacts.filter(([, value]) => Boolean(value));

  const getRoleIcon = (role: string) => {
    switch (role.toLowerCase()) {
      case "node":
        return <Cpu aria-hidden="true" size={14} className="letter-node-panel__role-icon letter-node-panel__role-icon--child" />;
      case "harness":
        return <Zap aria-hidden="true" size={14} className="letter-node-panel__role-icon letter-node-panel__role-icon--harness" />;
      default:
        return <Cpu aria-hidden="true" size={14} className="letter-node-panel__role-icon letter-node-panel__role-icon--child" />;
    }
  };

  return (
    <div className="letter-node-panel">
      <header className="letter-node-panel__header">
        <div className="letter-node-panel__header-left">
          <div className="letter-node-panel__title-row">
            {getRoleIcon(node.role)}
            <p className="letter-node-panel__code">{node.id}</p>
            <span className={`letter-node-panel__status-pill letter-node-panel__status-pill--${(node.status || "idle").toLowerCase()}`}>
              {node.status}
            </span>
          </div>
          <p className="letter-node-panel__role">{node.role}</p>
        </div>
        {onClose ? (
          <button aria-label="Close node" className="letter-node-panel__close-btn focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]" onClick={onClose} title="Close node" type="button">
            <X aria-hidden="true" size={15} />
            <span>Close</span>
          </button>
        ) : null}
      </header>

      <dl className="letter-node-panel__facts">
        {facts.map(([label, value]) => (
          <div className="letter-node-panel__fact-item" key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>

      {(() => {
        const pulse = runtime.inbox_this_pulse?.[node.id] ?? [];
        const train = runtime.trains?.[node.id] ?? [];
        const tools = (runtime.inflight_tools ?? []).filter((item) => item.node_id === node.id);
        const lnsCount = pulse.length + train.length + tools.length;
        if (!lnsCount && node.status === "idle") {
          return null;
        }
        return (
          <div className="letter-node-panel__lns">
            <div className="letter-node-panel__section-title">
              <Wrench aria-hidden="true" size={13} />
              <h4>Live now</h4>
              <span className="letter-node-panel__count-pill tabular-nums">{lnsCount || node.status}</span>
            </div>
            <ul className="letter-node-panel__lns-list">
              {tools.map((item) => (
                <li className="letter-node-panel__lns-row letter-node-panel__lns-row--run" key={item.call_id}>
                  <span className="letter-node-panel__dir-badge">tool</span>
                  <span>
                    {item.name}
                    {item.args_summary ? ` ${item.args_summary}` : ""} · {item.status || "running"}
                  </span>
                </li>
              ))}
              {pulse.map((item) => (
                <li className="letter-node-panel__lns-row letter-node-panel__lns-row--pulse" key={`p-${item.id}`}>
                  <span className="letter-node-panel__dir-badge">this pulse</span>
                  <span>
                    [{item.id}] {item.kind === "tool" ? item.name : `${item.from ?? ""}: ${item.text ?? ""}`}
                  </span>
                </li>
              ))}
              {train.map((item) => (
                <li className="letter-node-panel__lns-row letter-node-panel__lns-row--hold" key={`t-${item.id}`}>
                  <span className="letter-node-panel__dir-badge">queued</span>
                  <span>
                    [{item.id}] {item.kind === "tool" ? `${item.name} landed` : `${item.from ?? ""}: ${item.text ?? ""}`}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        );
      })()}

      <div className="letter-node-panel__section-title">
        <Mail aria-hidden="true" size={13} />
        <h4>Sends &amp; receives</h4>
        <span className="letter-node-panel__count-pill tabular-nums">{traffic.length}</span>
      </div>

      {traffic.length === 0 ? (
        <p className="letter-node-panel__empty-mail">No letters to or from this node yet.</p>
      ) : (
        <ol className="letter-node-panel__mail">
          {traffic.map((item) => {
            const rowKey = `${item.index}-${item.dir}-${item.from}-${item.to}`;
            const isCopied = copiedText === rowKey;
            return (
              <li
                className={`letter-node-panel__mail-item letter-node-panel__mail-item--${item.dir}`}
                key={rowKey}
              >
                <div className="letter-node-panel__mail-header">
                  <span className={`letter-node-panel__dir-badge letter-node-panel__dir-badge--${item.dir}`}>
                    {item.dir}
                  </span>
                  <span className="letter-node-panel__meta">
                    #{item.index} · <span className="letter-node-panel__op-tag">{item.op || "note"}</span> ·{" "}
                    {item.dir === "out" ? `→ ${item.to || "—"}` : `← ${item.from || "—"}`}
                  </span>
                  {item.text ? (
                    <button
                      type="button"
                      className="letter-node-panel__copy-btn"
                      onClick={() => handleCopy(item.text, rowKey)}
                      title="Copy letter content"
                      aria-label="Copy letter text"
                    >
                      {isCopied ? <Check aria-hidden="true" size={11} /> : <Copy aria-hidden="true" size={11} />}
                    </button>
                  ) : null}
                </div>
                {item.text ? <p className="letter-node-panel__mail-body">{item.text}</p> : null}
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}
