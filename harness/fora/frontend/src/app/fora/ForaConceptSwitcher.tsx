"use client";

import {
  Activity,
  Boxes,
  Bug,
  CheckCircle2,
  ChevronRight,
  ClipboardCheck,
  Code2,
  Download,
  FileSearch,
  FolderOpen,
  Gauge,
  GitBranch,
  Layers3,
  Play,
  Radar,
  ShieldCheck,
  TerminalSquare,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { CSSProperties } from "react";
import { useMemo, useState } from "react";

import styles from "./page.module.css";

type ConceptId = "trace-lite" | "runtime-tracer" | "ai-base" | "audit-service";

type Concept = {
  id: ConceptId;
  title: string;
  icon: LucideIcon;
  oneLine: string;
  productShape: string;
  sellPath: string;
  productionLesson: string;
  caution: string;
  score: {
    forge: number;
    ownership: number;
    sellable: number;
    effort: string;
  };
  demo: {
    primaryAction: string;
    secondaryAction: string;
    path: string;
    status: string;
    graph: string[];
    findings: Array<{ label: string; value: string; tone: "good" | "warn" | "bad" | "info" }>;
    checklist: string[];
    outputTitle: string;
    outputRows: string[];
  };
};

const concepts: Concept[] = [
  {
    id: "trace-lite",
    title: "Fora Trace Lite",
    icon: FileSearch,
    oneLine: "Offline scanner that maps a vibe-coded AI app folder.",
    productShape: "Local desktop/tool GUI: select folder, scan code, export AI app map.",
    sellPath: "$5-$20 Gumroad product, plus $30-$50 one-off audit report if needed.",
    productionLesson: "Static analysis, safe local file access, dependency detection, project maps, security-minded UX.",
    caution: "Do not promise deep correctness in v1. Promise a useful first map of the AI surface.",
    score: { forge: 9, ownership: 9, sellable: 8, effort: "30-45h" },
    demo: {
      primaryAction: "Scan folder",
      secondaryAction: "Export HTML report",
      path: "C:\\projects\\vibe-ai-demo",
      status: "Local scan ready. No code leaves the machine.",
      graph: ["frontend/app/page.tsx", "api/chat/route.ts", "lib/llm.ts", "tools/search.ts"],
      findings: [
        { label: "Providers", value: "OpenAI, Groq", tone: "info" },
        { label: "Prompt files", value: "6 detected", tone: "good" },
        { label: "Missing timeout", value: "2 LLM calls", tone: "warn" },
        { label: "Secret risk", value: ".env referenced safely", tone: "good" },
      ],
      checklist: [
        "Detect LLM providers and env names without reading secret values.",
        "Map frontend action to API route to LLM/tool/RAG file.",
        "Flag missing timeout, retry, logging, tests, and .env.example.",
      ],
      outputTitle: "AI app map",
      outputRows: [
        "Provider call: lib/llm.ts:42 -> openai.chat.completions.create",
        "Tool call: tools/search.ts:18 -> searchDocs(query)",
        "RAG clue: lib/vector.ts uses similaritySearch(topK=5)",
      ],
    },
  },
  {
    id: "runtime-tracer",
    title: "AI Runtime Tracer",
    icon: Activity,
    oneLine: "Tiny SDK and dashboard for live LLM/tool call traces.",
    productShape: "Python package plus local dashboard: decorate calls, run app, inspect traces.",
    sellPath: "$20-$50 developer tool, or $100 setup service for one app.",
    productionLesson: "Observability, middleware, decorators, SQLite traces, replay, latency and cost tracking.",
    caution: "More valuable than Trace Lite, but harder because it touches runtime behavior.",
    score: { forge: 10, ownership: 7, sellable: 8, effort: "45-70h" },
    demo: {
      primaryAction: "Start trace server",
      secondaryAction: "Replay selected run",
      path: "python app.py --with-fora-trace",
      status: "3 live spans captured from the sample chat run.",
      graph: ["POST /chat", "llm.generate", "tool.search_docs", "llm.final_answer"],
      findings: [
        { label: "Total latency", value: "2.41s", tone: "info" },
        { label: "Tool time", value: "480ms", tone: "good" },
        { label: "Retries", value: "1 provider retry", tone: "warn" },
        { label: "Cost estimate", value: "$0.0031", tone: "good" },
      ],
      checklist: [
        "Trace LLM inputs, outputs, tool calls, errors, latency, and rough cost.",
        "Store sessions locally in SQLite with replayable request payloads.",
        "Make the dashboard useful even when the user's app is messy.",
      ],
      outputTitle: "Trace timeline",
      outputRows: [
        "00.000 POST /chat received session=demo_42",
        "00.218 llm.generate model=gpt-4.1-mini tokens=812",
        "01.044 tool.search_docs returned 5 chunks",
        "02.410 final answer streamed successfully",
      ],
    },
  },
  {
    id: "ai-base",
    title: "Production AI App Base",
    icon: Boxes,
    oneLine: "Forkable AI app foundation with RAG, tools, tests, and Docker.",
    productShape: "Downloadable repo: FastAPI/Next foundation buyers build on top of.",
    sellPath: "$50 fixed product, but docs and support are the trust layer.",
    productionLesson: "Full-stack structure, config, testing, Docker, API contracts, RAG and agent boundaries.",
    caution: "Strong product, but it becomes documentation-heavy fast.",
    score: { forge: 8, ownership: 6, sellable: 7, effort: "60h+" },
    demo: {
      primaryAction: "Run smoke test",
      secondaryAction: "Open extension guide",
      path: "git clone ai-app-base && docker compose up",
      status: "Starter repo passes sample health, chat, upload, and retrieval checks.",
      graph: ["Next.js UI", "FastAPI /chat", "agent router", "rag engine", "provider adapter"],
      findings: [
        { label: "Tests", value: "24 passing", tone: "good" },
        { label: "Docker", value: "Clean boot", tone: "good" },
        { label: "Docs burden", value: "High", tone: "warn" },
        { label: "Support risk", value: "Buyer setup issues", tone: "warn" },
      ],
      checklist: [
        "Generalize learn project without DeFi-specific logic.",
        "Keep strong defaults instead of adding every possible provider and DB.",
        "Write extension guides for tools, providers, retrieval, and UI changes.",
      ],
      outputTitle: "Base repo health",
      outputRows: [
        "GET /health -> ok",
        "POST /chat -> streamed response with tool trace",
        "POST /rag/upload -> 12 chunks indexed",
        "pytest -> routes, retrieval, config, errors covered",
      ],
    },
  },
  {
    id: "audit-service",
    title: "AI App Cleanup Audit",
    icon: ClipboardCheck,
    oneLine: "Productized report for people who vibe-coded an AI app and feel lost.",
    productShape: "Semi-service powered by your scanner: run tool, inspect, send fixed-scope report.",
    sellPath: "$30-$100 service, easiest to sell early, but not passive.",
    productionLesson: "Reading real apps, spotting brittle architecture, writing useful engineering recommendations.",
    caution: "It is still service work unless the scanner carries most of the work.",
    score: { forge: 7, ownership: 8, sellable: 9, effort: "15-30h" },
    demo: {
      primaryAction: "Generate audit",
      secondaryAction: "Copy fix plan",
      path: "C:\\client-drops\\ai-chatbot",
      status: "Report draft created from scanner output and manual review notes.",
      graph: ["project intake", "scanner report", "manual review", "risk ranking", "fix plan"],
      findings: [
        { label: "Critical", value: "1 exposed key path", tone: "bad" },
        { label: "Warnings", value: "7 reliability issues", tone: "warn" },
        { label: "Quick wins", value: "5 fixes under 1h", tone: "good" },
        { label: "Delivery", value: "PDF + checklist", tone: "info" },
      ],
      checklist: [
        "Keep scope fixed: inspect, report, no custom build included.",
        "Use the same checklist every time so the work gets faster.",
        "Only sell what you can defend line by line.",
      ],
      outputTitle: "Audit report sections",
      outputRows: [
        "AI flow summary: where user input reaches the model",
        "Risk summary: secrets, missing timeouts, no logging, no tests",
        "Fix order: 1 day, 1 week, later",
      ],
    },
  },
];

const summaryRows = [
  ["Best first build", "Fora Trace Lite"],
  ["Deepest Forgefora learning", "AI Runtime Tracer"],
  ["Most sellable but heavy", "Production AI App Base"],
  ["Fastest money test", "AI App Cleanup Audit"],
];

function meterStyle(value: number) {
  return { "--meter-value": `${value * 10}%` } as CSSProperties;
}

function ToneDot({ tone }: { tone: Concept["demo"]["findings"][number]["tone"] }) {
  return <span className={`${styles.toneDot} ${styles[`toneDot_${tone}`]}`} aria-hidden="true" />;
}

export function ForaConceptSwitcher() {
  const [activeId, setActiveId] = useState<ConceptId>("trace-lite");
  const [runCount, setRunCount] = useState(1);
  const [exported, setExported] = useState(false);

  const active = useMemo(
    () => concepts.find((concept) => concept.id === activeId) ?? concepts[0],
    [activeId],
  );

  const ActiveIcon = active.icon;

  return (
    <main className={`misc3-fora ${styles.shell}`}>
      <section className={styles.topBar} aria-labelledby="fora-lab-title">
        <div>
          <p className={styles.origin}>Fora / Cultivate decision bench</p>
          <h1 id="fora-lab-title">Four possible things to build</h1>
          <p className={styles.lede}>
            A switchable prototype for testing which idea teaches production, stays ownable, and can become a
            sellable Fora-shaped product or service.
          </p>
        </div>
        <div className={styles.summaryGrid} aria-label="Current read">
          {summaryRows.map(([label, value]) => (
            <div className={styles.summaryCell} key={label}>
              <span>{label}</span>
              <strong>{value}</strong>
            </div>
          ))}
        </div>
      </section>

      <section className={styles.console} aria-label="Fora concept switcher">
        <nav className={styles.switcher} aria-label="Concept options">
          {concepts.map((concept) => {
            const Icon = concept.icon;
            const isActive = concept.id === active.id;
            return (
              <button
                className={`${styles.optionButton} ${isActive ? styles.optionButtonActive : ""}`}
                data-testid={`concept-${concept.id}`}
                key={concept.id}
                onClick={() => {
                  setActiveId(concept.id);
                  setExported(false);
                }}
                type="button"
                aria-pressed={isActive}
              >
                <Icon aria-hidden="true" size={18} />
                <span>
                  <strong>{concept.title}</strong>
                  <small>{concept.oneLine}</small>
                </span>
                <ChevronRight aria-hidden="true" size={16} />
              </button>
            );
          })}
        </nav>

        <div className={styles.workbench}>
          <header className={styles.workbenchHeader}>
            <div className={styles.titleCluster}>
              <span className={styles.appIcon}>
                <ActiveIcon aria-hidden="true" size={24} />
              </span>
              <div>
                <p className={styles.origin}>{active.productShape}</p>
                <h2>{active.title}</h2>
              </div>
            </div>
            <div className={styles.headerActions}>
              <button
                className={styles.primaryButton}
                data-testid="concept-primary-action"
                onClick={() => setRunCount((count) => count + 1)}
                type="button"
              >
                <Play aria-hidden="true" size={16} />
                {active.demo.primaryAction}
              </button>
              <button
                className={styles.secondaryButton}
                data-testid="concept-secondary-action"
                onClick={() => setExported(true)}
                type="button"
              >
                <Download aria-hidden="true" size={16} />
                {active.demo.secondaryAction}
              </button>
            </div>
          </header>

          <div className={styles.mainGrid}>
            <section className={styles.previewPanel} aria-label="Prototype preview">
              <div className={styles.windowChrome}>
                <span />
                <span />
                <span />
                <strong>offline local preview</strong>
              </div>
              <div className={styles.previewBody}>
                <div className={styles.pathRow}>
                  <FolderOpen aria-hidden="true" size={17} />
                  <span>{active.demo.path}</span>
                </div>
                <div className={styles.statusStrip}>
                  <ShieldCheck aria-hidden="true" size={17} />
                  <span>{active.demo.status}</span>
                  <strong>pass {runCount}</strong>
                </div>

                <div className={styles.flowGraph} aria-label="Flow graph">
                  {active.demo.graph.map((node, index) => (
                    <div className={styles.flowNode} key={node}>
                      <span>{String(index + 1).padStart(2, "0")}</span>
                      <strong>{node}</strong>
                    </div>
                  ))}
                </div>

                <div className={styles.findingGrid}>
                  {active.demo.findings.map((finding) => (
                    <div className={styles.finding} key={finding.label}>
                      <ToneDot tone={finding.tone} />
                      <span>{finding.label}</span>
                      <strong>{finding.value}</strong>
                    </div>
                  ))}
                </div>
              </div>
            </section>

            <aside className={styles.logicPanel} aria-label="Decision notes">
              <div className={styles.noteBlock}>
                <h3>Why it might work</h3>
                <p>{active.sellPath}</p>
              </div>
              <div className={styles.noteBlock}>
                <h3>Production learning</h3>
                <p>{active.productionLesson}</p>
              </div>
              <div className={styles.noteBlock}>
                <h3>Risk</h3>
                <p>{active.caution}</p>
              </div>
              <div className={styles.scoreGrid} aria-label="Concept scores">
                <div>
                  <span>Forgefora fit</span>
                  <div className={styles.meter} style={meterStyle(active.score.forge)} />
                  <strong>{active.score.forge}/10</strong>
                </div>
                <div>
                  <span>Line ownership</span>
                  <div className={styles.meter} style={meterStyle(active.score.ownership)} />
                  <strong>{active.score.ownership}/10</strong>
                </div>
                <div>
                  <span>Sellability</span>
                  <div className={styles.meter} style={meterStyle(active.score.sellable)} />
                  <strong>{active.score.sellable}/10</strong>
                </div>
                <div>
                  <span>First slice</span>
                  <strong>{active.score.effort}</strong>
                </div>
              </div>
            </aside>
          </div>

          <div className={styles.bottomGrid}>
            <section className={styles.outputPanel} aria-label="Output preview">
              <div className={styles.panelHeader}>
                <TerminalSquare aria-hidden="true" size={18} />
                <h3>{active.demo.outputTitle}</h3>
                {exported ? <span className={styles.exported}>Export staged</span> : null}
              </div>
              <ul className={styles.outputList}>
                {active.demo.outputRows.map((row) => (
                  <li key={row}>
                    <Code2 aria-hidden="true" size={15} />
                    <span>{row}</span>
                  </li>
                ))}
              </ul>
            </section>

            <section className={styles.outputPanel} aria-label="Build checklist">
              <div className={styles.panelHeader}>
                <CheckCircle2 aria-hidden="true" size={18} />
                <h3>V1 build truth</h3>
              </div>
              <ul className={styles.checkList}>
                {active.demo.checklist.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </section>
          </div>
        </div>
      </section>

      <section className={styles.compareStrip} aria-label="Concept comparison">
        <div>
          <Radar aria-hidden="true" size={18} />
          <span>Question</span>
          <strong>Can this teach production and later become part of Fora?</strong>
        </div>
        <div>
          <GitBranch aria-hidden="true" size={18} />
          <span>Best sequence</span>
          <strong>Static scanner {">"} runtime tracer {">"} paid audits {">"} deeper app base only if still exciting.</strong>
        </div>
        <div>
          <Gauge aria-hidden="true" size={18} />
          <span>30-60h rule</span>
          <strong>Ship a useful local slice before any huge docs, packaging, or SaaS promise.</strong>
        </div>
        <div>
          <Layers3 aria-hidden="true" size={18} />
          <span>Not a job</span>
          <strong>Build the reusable inspection engine once; sell the same output shape repeatedly.</strong>
        </div>
        <div>
          <Bug aria-hidden="true" size={18} />
          <span>Hard no</span>
          <strong>No custom app builds inside the first product promise.</strong>
        </div>
      </section>
    </main>
  );
}
