"use client";

import { Activity, ArrowRight, CheckCircle, FilePlus2, MessageSquare, OctagonAlert, Sparkles, Zap } from "lucide-react";
import type { LetterRuntime } from "./letterRuntime";

type Props = {
  runtime: LetterRuntime;
};

export function LetterEventsRail({ runtime }: Props) {
  const getOpIcon = (op: string) => {
    switch ((op || "").toLowerCase()) {
      case "create":
        return <FilePlus2 aria-hidden="true" size={12} className="letter-events-rail__op-icon letter-events-rail__op-icon--create" />;
      case "letter":
        return <MessageSquare aria-hidden="true" size={12} className="letter-events-rail__op-icon letter-events-rail__op-icon--letter" />;
      case "stop":
        return <OctagonAlert aria-hidden="true" size={12} className="letter-events-rail__op-icon letter-events-rail__op-icon--stop" />;
      case "up":
        return <CheckCircle aria-hidden="true" size={12} className="letter-events-rail__op-icon letter-events-rail__op-icon--up" />;
      default:
        return <Zap aria-hidden="true" size={12} className="letter-events-rail__op-icon" />;
    }
  };

  return (
    <aside aria-label="Events" className="letter-events-rail">
      <header className="letter-events-rail__header">
        <div className="letter-events-rail__header-title">
          <Activity aria-hidden="true" size={14} className="letter-events-rail__title-icon" />
          <h3>Events</h3>
        </div>
        <span className="letter-events-rail__badge">{runtime.activations.length}</span>
      </header>
      {runtime.activations.length === 0 ? (
        <div className="letter-events-rail__empty">
          <Sparkles aria-hidden="true" size={20} className="letter-events-rail__empty-icon" />
          <p>Every create, letter, up, and stop, in order.</p>
        </div>
      ) : (
        <ol className="letter-events-rail__list">
          {runtime.activations.map((item, index) => (
            <li
              className={`letter-events-rail__item letter-events-rail__item--${item.op || "note"}`}
              key={`${item.op}-${item.from}-${item.to}-${index}`}
            >
              <div className="letter-events-rail__item-header">
                <span className="letter-events-rail__op">
                  {getOpIcon(item.op)}
                  <span className="letter-events-rail__op-num">#{index + 1}</span>
                  <span className="letter-events-rail__op-name">{item.op || "note"}</span>
                </span>
                <span className="letter-events-rail__path">
                  <span className="letter-events-rail__node-badge">{item.from || "—"}</span>
                  <ArrowRight aria-hidden="true" size={10} className="letter-events-rail__arrow" />
                  <span className="letter-events-rail__node-badge">{item.to || "—"}</span>
                </span>
              </div>
              {item.text ? <span className="letter-events-rail__text">{item.text}</span> : null}
            </li>
          ))}
        </ol>
      )}
    </aside>
  );
}
