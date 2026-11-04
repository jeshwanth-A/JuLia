"use client";

import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import {
  getAgentBudget,
  getApiBaseUrl,
  getBrainStatus,
  getDevStack,
  getMonitorSnapshot,
  postDevStack,
  type AgentBudget,
  type BrainStatus,
  type DevStackState,
  type MonitorPathSnapshot,
  type MonitorSnapshot,
} from "@/lib/api";
import {
  getActiveForgeRuntimeMode,
  type ForgeRuntimeMode,
} from "@/lib/forgeRuntimeMode";

type Tone = "ok" | "warn" | "error" | "checking" | "idle";
type MonitorTabId = "overview" | "app" | "system" | "signals";

interface ProbeResult {
  id: string;
  label: string;
  tone: Tone;
  value: string;
  detail: string;
  latencyMs: number | null;
  scope: "app" | "system" | "runtime";
}

interface LatencySample {
  t: number;
  apiMs: number;
  engineMs: number | null;
}

const REFRESH_MS = 8000;
const HISTORY_MAX = 36;
const TAB_STORAGE_KEY = "fora.monitor.tab.v1";

const TABS: Array<{ id: MonitorTabId; label: string; note: string }> = [
  { id: "overview", label: "Overview", note: "Health at a glance" },
  { id: "app", label: "App", note: "Fora · JuLia · modes · app storage" },
  { id: "system", label: "System", note: "Disk · RAM · host" },
  { id: "signals", label: "Signals", note: "Probes · latency · SLO" },
];

function toneFromStatus(status: string | undefined | null, critical = false): Tone {
  const token = String(status ?? "").trim().toLowerCase();
  if (!token || token === "checking") return "checking";
  if (token === "ok" || token === "online" || token === "healthy" || token === "ready") return "ok";
  if (token === "degraded" || token === "warn" || token === "warning") return "warn";
  if (token === "error" || token === "offline" || token === "misconfigured" || token === "down" || token === "fail") {
    return "error";
  }
  return critical ? "warn" : "idle";
}

function toneLabel(tone: Tone): string {
  if (tone === "ok") return "OK";
  if (tone === "warn") return "WARN";
  if (tone === "error") return "ERR";
  if (tone === "checking") return "…";
  return "—";
}

function formatBytes(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value) || value < 0) return "—";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let n = value;
  let i = 0;
  while (n >= 1024 && i < units.length - 1) {
    n /= 1024;
    i += 1;
  }
  const digits = i === 0 ? 0 : n >= 10 ? 1 : 2;
  return `${n.toFixed(digits)} ${units[i]}`;
}

function formatMs(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return "—";
  if (value < 1000) return `${Math.round(value)} ms`;
  return `${(value / 1000).toFixed(2)} s`;
}

function formatUsd(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return "—";
  return new Intl.NumberFormat(undefined, {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 2,
  }).format(value);
}

function formatNumber(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return "—";
  return new Intl.NumberFormat().format(Math.round(value));
}

function percent(part: number | null | undefined, total: number | null | undefined): number {
  if (part == null || total == null || !total || total <= 0) return 0;
  return Math.max(0, Math.min(100, (part / total) * 100));
}

function overallTone(probes: ProbeResult[], snapshot: MonitorSnapshot | null): Tone {
  const readiness = toneFromStatus(snapshot?.overall?.readiness ?? snapshot?.overall?.status, true);
  if (readiness === "error" || probes.some((p) => p.tone === "error")) return "error";
  if (readiness === "warn" || probes.some((p) => p.tone === "warn")) return "warn";
  if (probes.some((p) => p.tone === "checking") || !snapshot) return "checking";
  return "ok";
}

function readStoredTab(): MonitorTabId {
  if (typeof window === "undefined") return "overview";
  const value = window.localStorage.getItem(TAB_STORAGE_KEY);
  if (value === "overview" || value === "app" || value === "system" || value === "signals") {
    return value;
  }
  return "overview";
}

function Sparkline({ values, tone = "ok" }: { values: number[]; tone?: Tone }) {
  const width = 160;
  const height = 40;
  if (values.length < 2) {
    return <div className="monitor-sparkline monitor-sparkline--empty">collecting…</div>;
  }
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = Math.max(1, max - min);
  const points = values
    .map((v, i) => {
      const x = (i / (values.length - 1)) * width;
      const y = height - ((v - min) / span) * (height - 4) - 2;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  const stroke =
    tone === "error" ? "var(--app-error, #f87171)" : tone === "warn" ? "#fbbf24" : "var(--app-success, #34d399)";
  return (
    <svg aria-hidden className="monitor-sparkline" height={height} viewBox={`0 0 ${width} ${height}`} width={width}>
      <polyline fill="none" points={points} stroke={stroke} strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" />
    </svg>
  );
}

function MeterBar({
  value,
  max = 100,
  tone = "ok",
  label,
}: {
  value: number;
  max?: number;
  tone?: Tone;
  label?: string;
}) {
  const pct = max > 0 ? Math.max(0, Math.min(100, (value / max) * 100)) : 0;
  return (
    <div className="monitor-meter" title={label}>
      <div
        aria-label={label ?? "usage"}
        aria-valuemax={max}
        aria-valuemin={0}
        aria-valuenow={Math.round(pct)}
        className="monitor-meter__track"
        role="progressbar"
      >
        <div className={`monitor-meter__fill monitor-meter__fill--${tone}`} style={{ width: `${pct}%` }} />
      </div>
      {label ? <span className="monitor-meter__label">{label}</span> : null}
    </div>
  );
}

function StatusDot({ tone }: { tone: Tone }) {
  return <span aria-hidden className={`monitor-dot monitor-dot--${tone}`} />;
}

function MetricCard({
  label,
  value,
  detail,
  tone = "idle",
  children,
}: {
  label: string;
  value: string;
  detail?: string;
  tone?: Tone;
  children?: ReactNode;
}) {
  return (
    <article className={`monitor-metric monitor-metric--${tone}`}>
      <div className="monitor-metric__top">
        <span className="monitor-metric__label">{label}</span>
        <span className={`monitor-pill monitor-pill--${tone}`}>{toneLabel(tone)}</span>
      </div>
      <div className="monitor-metric__value">{value}</div>
      {detail ? <div className="monitor-metric__detail">{detail}</div> : null}
      {children}
    </article>
  );
}

function Section({
  title,
  count,
  children,
}: {
  title: string;
  count?: number | string;
  children: ReactNode;
}) {
  return (
    <section className="monitor-section">
      <div className="monitor-section__head">
        <h3 className="monitor-section__title">{title}</h3>
        {count != null ? <span className="monitor-section__count">{count}</span> : null}
      </div>
      {children}
    </section>
  );
}

function RootRow({ name, root, shareOf }: { name: string; root?: MonitorPathSnapshot; shareOf?: number }) {
  const bytes = root?.bytes ?? null;
  const pct = shareOf && bytes != null ? percent(bytes, shareOf) : 0;
  return (
    <div className="monitor-root-row">
      <div className="monitor-root-row__head">
        <span className="monitor-root-row__name">{name}</span>
        <span className="monitor-root-row__size">{formatBytes(bytes)}</span>
      </div>
      <MeterBar tone={pct > 60 ? "warn" : "ok"} value={pct} />
      <div className="monitor-root-row__path">{root?.path || "—"}</div>
      {!root?.exists ? <div className="monitor-root-row__missing">missing</div> : null}
    </div>
  );
}

/**
 * Ops monitor — tabbed App vs System vs Signals.
 */
export function MonitorPanel() {
  const [tab, setTab] = useState<MonitorTabId>("overview");
  const [snapshot, setSnapshot] = useState<MonitorSnapshot | null>(null);
  const [probes, setProbes] = useState<ProbeResult[]>([]);
  const [brain, setBrain] = useState<BrainStatus | null>(null);
  const [budget, setBudget] = useState<AgentBudget | null>(null);
  const [history, setHistory] = useState<LatencySample[]>([]);
  const [lastRefresh, setLastRefresh] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const [secondsLeft, setSecondsLeft] = useState(REFRESH_MS / 1000);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [stack, setStack] = useState<DevStackState | null>(null);
  const [stackAgent, setStackAgent] = useState("forge");
  const [stackEngine, setStackEngine] = useState("opencode");
  const [stackBusy, setStackBusy] = useState(false);
  const [stackNote, setStackNote] = useState<string | null>(null);
  const runIdRef = useRef(0);
  const inFlightRef = useRef(false);
  const [shellMode, setShellMode] = useState<ForgeRuntimeMode>("dev");

  useEffect(() => {
    setTab(readStoredTab());
  }, []);

  useEffect(() => {
    const refresh = () => setShellMode(getActiveForgeRuntimeMode());
    refresh();
    window.addEventListener("forge:runtime-mode-changed", refresh);
    window.addEventListener("storage", refresh);
    return () => {
      window.removeEventListener("forge:runtime-mode-changed", refresh);
      window.removeEventListener("storage", refresh);
    };
  }, []);

  useEffect(() => {
    if (shellMode !== "dev") {
      return;
    }
    let cancelled = false;
    void getDevStack()
      .then((next) => {
        if (cancelled) return;
        setStack(next);
        if (next.selected?.agent_id) setStackAgent(next.selected.agent_id);
        if (next.selected?.engine_id) setStackEngine(next.selected.engine_id);
      })
      .catch(() => {
        if (!cancelled) setStackNote("Stack picker unavailable.");
      });
    return () => {
      cancelled = true;
    };
  }, [shellMode]);

  const selectTab = useCallback((next: MonitorTabId) => {
    setTab(next);
    if (typeof window !== "undefined") {
      window.localStorage.setItem(TAB_STORAGE_KEY, next);
    }
  }, []);

  const runChecks = useCallback(async (signal?: AbortSignal) => {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    const runId = ++runIdRef.current;
    setRefreshing(true);
    setErrorBanner(null);

    const requestSignal = () =>
      signal
        ? AbortSignal.any([signal, AbortSignal.timeout(5000)])
        : AbortSignal.timeout(5000);
    const finishRun = () => {
      inFlightRef.current = false;
      if (runId === runIdRef.current) setRefreshing(false);
    };

    const base = getApiBaseUrl().replace(/\/$/, "");
    const mode = getActiveForgeRuntimeMode();
    const nextProbes: ProbeResult[] = [];
    let apiMs: number | null = null;
    let engineMs: number | null = null;
    let snap: MonitorSnapshot | null = null;

    nextProbes.push({
      id: "shell",
      label: "Shell mode",
      tone: "ok",
      value: mode === "dev" ? "Dev" : "Fora",
      detail: mode === "dev" ? "Full builder shell" : "Difference-filtered shell",
      latencyMs: null,
      scope: "app",
    });

    try {
      const started = performance.now();
      snap = await getMonitorSnapshot(requestSignal());
      apiMs = performance.now() - started;
      if (runId === runIdRef.current) setSnapshot(snap);

      const readiness = String(snap.overall?.readiness ?? snap.overall?.status ?? "ok");
      nextProbes.push({
        id: "api",
        label: "API monitor",
        tone: apiMs > 750 ? "warn" : toneFromStatus(readiness, true),
        value: formatMs(apiMs),
        detail: `${snap.overall?.service || "forge-api"} · ${snap.overall?.release || "?"} · ${readiness}`,
        latencyMs: apiMs,
        scope: "runtime",
      });

      const eng = snap.app?.engine;
      nextProbes.push({
        id: "engine-meta",
        label: "Engine meta",
        tone: eng?.healthy === false ? "error" : toneFromStatus(String(eng?.status ?? "")),
        value: eng?.healthy ? "online" : String(eng?.status ?? "—"),
        detail: `${eng?.host ?? "?"}:${eng?.port ?? "?"}`,
        latencyMs: null,
        scope: "app",
      });

      const disk = snap.system?.disk;
      if (disk?.used_percent != null) {
        nextProbes.push({
          id: "sys-disk",
          label: "System disk",
          tone:
            disk.used_percent > 92
              ? "error"
              : disk.used_percent > 85
                ? "warn"
                : toneFromStatus(disk.status),
          value: `${disk.used_percent.toFixed(1)}%`,
          detail: `${formatBytes(disk.used_bytes)} / ${formatBytes(disk.total_bytes)}`,
          latencyMs: null,
          scope: "system",
        });
      }

      const mem = snap.system?.memory;
      if (mem?.percent != null) {
        nextProbes.push({
          id: "sys-ram",
          label: "System RAM",
          tone: mem.percent > 92 ? "error" : mem.percent > 85 ? "warn" : "ok",
          value: `${Number(mem.percent).toFixed(0)}%`,
          detail: `${formatBytes(mem.used_bytes)} / ${formatBytes(mem.total_bytes)}`,
          latencyMs: null,
          scope: "system",
        });
      }

      const appBytes = snap.app?.storage?.total_bytes;
      nextProbes.push({
        id: "app-storage",
        label: "App storage",
        tone: "ok",
        value: formatBytes(appBytes),
        detail: snap.app?.storage?.label || "JuLia profile data",
        latencyMs: null,
        scope: "app",
      });
    } catch (error) {
      if (signal?.aborted) {
        finishRun();
        return;
      }
      if (runId === runIdRef.current) setSnapshot(null);
      nextProbes.push({
        id: "api",
        label: "API monitor",
        tone: "error",
        value: "down",
        detail: error instanceof Error ? error.message : "Monitor snapshot failed",
        latencyMs: null,
        scope: "runtime",
      });
      if (runId === runIdRef.current) setErrorBanner("Monitor snapshot failed — is the API up?");
    }

    try {
      const started = performance.now();
      const response = await fetch(`${base}/api/runtime/opencode/health`, {
        cache: "no-store",
        credentials: "include",
        signal: requestSignal(),
      });
      await response.body?.cancel();
      engineMs = performance.now() - started;
      nextProbes.push({
        id: "engine-live",
        label: "Engine probe",
        tone: response.ok ? (engineMs > 1000 ? "warn" : "ok") : response.status === 401 ? "warn" : "error",
        value: response.ok ? formatMs(engineMs) : response.status === 401 ? "auth" : `HTTP ${response.status}`,
        detail: response.ok ? "OpenCode health ok" : response.status === 401 ? "Sign in for live engine probe" : "Probe failed",
        latencyMs: engineMs,
        scope: "runtime",
      });
    } catch (error) {
      if (signal?.aborted) {
        finishRun();
        return;
      }
      nextProbes.push({
        id: "engine-live",
        label: "Engine probe",
        tone: "error",
        value: "down",
        detail: error instanceof Error ? error.message : "Engine probe failed",
        latencyMs: null,
        scope: "runtime",
      });
    }

    try {
      const brainPayload = await getBrainStatus(requestSignal());
      if (runId === runIdRef.current) setBrain(brainPayload);
      nextProbes.push({
        id: "brain",
        label: "Brain",
        tone: brainPayload.health_ok ? "ok" : "warn",
        value: brainPayload.connection_state || brainPayload.mode || "—",
        detail: brainPayload.label || brainPayload.brain_id,
        latencyMs: null,
        scope: "app",
      });
    } catch {
      if (signal?.aborted) {
        finishRun();
        return;
      }
      if (runId === runIdRef.current) setBrain(null);
      nextProbes.push({
        id: "brain",
        label: "Brain",
        tone: "idle",
        value: "n/a",
        detail: "Unavailable",
        latencyMs: null,
        scope: "app",
      });
    }

    try {
      const budgetPayload = await getAgentBudget(requestSignal());
      if (runId === runIdRef.current) setBudget(budgetPayload);
      const spentRatio =
        budgetPayload.budget_total_usd > 0
          ? budgetPayload.budget_spent_usd / budgetPayload.budget_total_usd
          : 0;
      nextProbes.push({
        id: "budget",
        label: "Agent budget",
        tone: spentRatio > 0.9 ? "error" : spentRatio > 0.7 ? "warn" : "ok",
        value: formatUsd(budgetPayload.budget_remaining_usd),
        detail: `${formatUsd(budgetPayload.budget_spent_usd)} spent · ${formatNumber(budgetPayload.tokens_used)} tokens`,
        latencyMs: null,
        scope: "app",
      });
    } catch {
      if (signal?.aborted) {
        finishRun();
        return;
      }
      if (runId === runIdRef.current) setBudget(null);
      nextProbes.push({
        id: "budget",
        label: "Agent budget",
        tone: "idle",
        value: "n/a",
        detail: "Sign in for live budget",
        latencyMs: null,
        scope: "app",
      });
    }

    if (runId !== runIdRef.current) {
      finishRun();
      return;
    }

    setProbes(nextProbes);
    if (apiMs != null) {
      setHistory((prev) => {
        const sample: LatencySample = { t: Date.now(), apiMs, engineMs };
        const next = [...prev, sample];
        return next.length > HISTORY_MAX ? next.slice(next.length - HISTORY_MAX) : next;
      });
    }
    setLastRefresh(new Date().toLocaleTimeString());
    setSecondsLeft(REFRESH_MS / 1000);
    finishRun();
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void runChecks(controller.signal);
    const poll = window.setInterval(() => {
      if (!inFlightRef.current) void runChecks();
    }, REFRESH_MS);
    const tick = window.setInterval(() => {
      setSecondsLeft((s) => Math.max(0, s - 1));
    }, 1000);
    return () => {
      controller.abort();
      window.clearInterval(poll);
      window.clearInterval(tick);
    };
  }, [runChecks]);

  const tone = overallTone(probes, snapshot);
  const apiHistory = useMemo(() => history.map((h) => h.apiMs), [history]);
  const lastApi = history.length ? history[history.length - 1].apiMs : null;
  const lastEngine = history.length ? history[history.length - 1].engineMs : null;
  const avgApi = apiHistory.length ? apiHistory.reduce((a, b) => a + b, 0) / apiHistory.length : null;

  const disk = snapshot?.system?.disk;
  const memory = snapshot?.system?.memory;
  const appStorage = snapshot?.app?.storage;
  const roots = appStorage?.roots ?? {};
  const appTotal = appStorage?.total_bytes ?? 0;
  const diskUsedPct = disk?.used_percent ?? percent(disk?.used_bytes, disk?.total_bytes);
  const memPct = memory?.percent ?? percent(memory?.used_bytes, memory?.total_bytes);
  const diskTone: Tone = diskUsedPct > 92 ? "error" : diskUsedPct > 85 ? "warn" : "ok";
  const memTone: Tone =
    memory?.percent == null ? "idle" : memPct > 92 ? "error" : memPct > 85 ? "warn" : "ok";

  const slo = snapshot?.slo as
    | {
        availability_target_percent?: number;
        latency_p95_target_ms?: number;
        error_rate_target_ratio?: number;
        source_of_truth?: Record<string, string>;
      }
    | undefined;
  const obs = snapshot?.observability as Record<string, unknown> | undefined;

  const appProbes = probes.filter((p) => p.scope === "app");
  const systemProbes = probes.filter((p) => p.scope === "system");
  const runtimeProbes = probes.filter((p) => p.scope === "runtime");

  return (
    <div className="monitor-panel monitor-panel--ops">
      <header className="monitor-panel__header">
        <div className="monitor-panel__heading">
          <div className="monitor-panel__title-row">
            <h2 className="monitor-panel__title">Monitor</h2>
            <span className={`monitor-pill monitor-pill--lg monitor-pill--${tone}`}>
              <StatusDot tone={tone} />
              {tone === "ok" ? "Healthy" : tone === "warn" ? "Degraded" : tone === "error" ? "Failing" : "Checking"}
            </span>
          </div>
          <p className="monitor-panel__copy">
            App (Fora / JuLia) and System (disk / RAM) separated. Live every {REFRESH_MS / 1000}s.
          </p>
        </div>
        <div className="monitor-panel__meta">
          {lastRefresh ? <span className="route-chip">Updated {lastRefresh}</span> : null}
          <span className="route-chip">Next {secondsLeft}s</span>
          <span className="route-chip">{shellMode}</span>
          <button
            className="route-btn route-btn--secondary route-btn--small"
            disabled={refreshing}
            onClick={() => void runChecks()}
            type="button"
          >
            {refreshing ? "Refreshing…" : "Refresh now"}
          </button>
        </div>
      </header>

      {shellMode === "dev" ? (
        <section aria-label="Agent and engine stack" className="monitor-card" style={{ marginBottom: 16 }}>
          <div className="monitor-card__head">
            <span className="monitor-card__label">Stack</span>
          </div>
          <p className="monitor-card__detail">
            Fora talks only to the agent. Apply starts the engine and wraps its URL onto the agent.
          </p>
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "center", marginTop: 8 }}>
            <label>
              Agent{" "}
              <select
                value={stackAgent}
                onChange={(event) => setStackAgent(event.target.value)}
              >
                {(stack?.agents?.length ? stack.agents : [{ id: "forge", title: "Forge" }]).map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.title || item.id}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Engine{" "}
              <select
                value={stackEngine}
                onChange={(event) => setStackEngine(event.target.value)}
              >
                {(stack?.engines?.length ? stack.engines : [{ id: "opencode", title: "OpenCode" }]).map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.title || item.id}
                  </option>
                ))}
              </select>
            </label>
            <button
              className="route-btn route-btn--secondary route-btn--small"
              disabled={stackBusy}
              onClick={() => {
                setStackBusy(true);
                setStackNote(null);
                void postDevStack(stackAgent, stackEngine, true)
                  .then(() => setStackNote("Started. Fora talks only to the agent."))
                  .catch((error: unknown) =>
                    setStackNote(error instanceof Error ? error.message : "Start failed."),
                  )
                  .finally(() => setStackBusy(false));
              }}
              type="button"
            >
              {stackBusy ? "Starting…" : "Apply & start"}
            </button>
          </div>
          {stackNote ? <p className="monitor-card__detail">{stackNote}</p> : null}
        </section>
      ) : null}

      <nav aria-label="Monitor sections" className="monitor-tabs">
        {TABS.map((item) => {
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              aria-current={active ? "page" : undefined}
              className={`monitor-tabs__item${active ? " monitor-tabs__item--active" : ""}`}
              onClick={() => selectTab(item.id)}
              type="button"
            >
              <span className="monitor-tabs__label">{item.label}</span>
              <span className="monitor-tabs__note">{item.note}</span>
            </button>
          );
        })}
      </nav>

      {errorBanner ? <div className="monitor-banner monitor-banner--error">{errorBanner}</div> : null}

      {tab === "overview" ? (
        <>
          <section className="monitor-hero" aria-label="Key metrics">
            <MetricCard
              detail={`${snapshot?.overall?.service || "forge-api"} · ${snapshot?.overall?.readiness || "—"}`}
              label="Stack"
              tone={tone}
              value={tone === "ok" ? "Healthy" : tone === "warn" ? "Degraded" : tone === "error" ? "Failing" : "…"}
            >
              <div className="monitor-metric__foot">
                release {snapshot?.overall?.release || "—"} · env {snapshot?.overall?.environment || "—"}
              </div>
            </MetricCard>
            <MetricCard
              detail="monitor + health payload"
              label="API latency"
              tone={lastApi == null ? "checking" : lastApi > 750 ? "warn" : "ok"}
              value={formatMs(lastApi)}
            >
              <Sparkline tone={lastApi != null && lastApi > 750 ? "warn" : "ok"} values={apiHistory} />
              <div className="monitor-metric__foot">avg {formatMs(avgApi)}</div>
            </MetricCard>
            <MetricCard
              detail={appStorage?.label || "JuLia profile data"}
              label="App storage"
              tone="ok"
              value={formatBytes(appTotal)}
            >
              <div className="monitor-metric__foot">{Object.keys(roots).length} roots tracked</div>
            </MetricCard>
            <MetricCard
              detail={disk ? `${formatBytes(disk.free_bytes)} free` : "system volume"}
              label="System disk"
              tone={disk ? diskTone : "idle"}
              value={disk ? `${Number(diskUsedPct).toFixed(1)}%` : "—"}
            >
              <MeterBar label={`${formatBytes(disk?.used_bytes)} used`} tone={diskTone} value={Number(diskUsedPct)} />
            </MetricCard>
            <MetricCard
              detail={memory?.source ? `source: ${memory.source}` : "host memory"}
              label="System RAM"
              tone={memTone}
              value={memory?.percent != null ? `${Number(memPct).toFixed(0)}%` : "—"}
            >
              <MeterBar
                label={`${formatBytes(memory?.used_bytes)} / ${formatBytes(memory?.total_bytes)}`}
                tone={memTone}
                value={Number(memPct)}
              />
            </MetricCard>
            <MetricCard
              detail={shellMode === "dev" ? "Full builder shell" : "Publish shell"}
              label="Shell mode"
              tone="ok"
              value={shellMode === "dev" ? "Dev" : "Fora"}
            >
              <div className="monitor-metric__foot">
                engine probe {formatMs(lastEngine)} · host {snapshot?.system?.hostname || "—"}
              </div>
            </MetricCard>
          </section>

          <div className="monitor-columns">
            <Section count={appProbes.length} title="App snapshot">
              <div className="monitor-grid">
                {appProbes.slice(0, 6).map((row) => (
                  <article className={`monitor-card monitor-card--${row.tone}`} key={row.id}>
                    <div className="monitor-card__head">
                      <StatusDot tone={row.tone} />
                      <span className="monitor-card__label">{row.label}</span>
                      <span className={`monitor-pill monitor-pill--${row.tone}`}>{toneLabel(row.tone)}</span>
                    </div>
                    <div className="monitor-card__value">{row.value}</div>
                    <div className="monitor-card__detail">{row.detail}</div>
                  </article>
                ))}
              </div>
            </Section>
            <Section count={systemProbes.length} title="System snapshot">
              <div className="monitor-grid">
                {systemProbes.length === 0 ? (
                  <p className="monitor-empty">Waiting for system metrics…</p>
                ) : (
                  systemProbes.map((row) => (
                    <article className={`monitor-card monitor-card--${row.tone}`} key={row.id}>
                      <div className="monitor-card__head">
                        <StatusDot tone={row.tone} />
                        <span className="monitor-card__label">{row.label}</span>
                        <span className={`monitor-pill monitor-pill--${row.tone}`}>{toneLabel(row.tone)}</span>
                      </div>
                      <div className="monitor-card__value">{row.value}</div>
                      <div className="monitor-card__detail">{row.detail}</div>
                    </article>
                  ))
                )}
              </div>
            </Section>
          </div>
        </>
      ) : null}

      {tab === "app" ? (
        <>
          <section className="monitor-hero monitor-hero--3" aria-label="App identity">
            <MetricCard
              detail={snapshot?.app?.engine_lineage || "JuLia / Forge"}
              label="Product"
              tone="ok"
              value={snapshot?.app?.product || "Fora"}
            />
            <MetricCard
              detail={`api mode ${snapshot?.app?.api_mode || "—"}`}
              label="Release"
              tone="ok"
              value={snapshot?.app?.release || "—"}
            />
            <MetricCard
              detail={shellMode === "dev" ? snapshot?.app?.shell_modes?.dev : snapshot?.app?.shell_modes?.publish}
              label="Active shell"
              tone="ok"
              value={shellMode === "dev" ? "Dev" : "Fora"}
            />
          </section>

          <div className="monitor-columns">
            <Section title="App services">
              <div className="monitor-grid">
                <article className={`monitor-card monitor-card--${toneFromStatus(String(snapshot?.app?.persistence?.status), true)}`}>
                  <div className="monitor-card__head">
                    <StatusDot tone={toneFromStatus(String(snapshot?.app?.persistence?.status), true)} />
                    <span className="monitor-card__label">Persistence</span>
                  </div>
                  <div className="monitor-card__value">{String(snapshot?.app?.persistence?.mode ?? "—")}</div>
                  <div className="monitor-card__detail">
                    {snapshot?.app?.persistence?.using_supabase ? "supabase" : "local"} ·{" "}
                    {String(snapshot?.app?.persistence?.status ?? "")}
                  </div>
                </article>
                <article className={`monitor-card monitor-card--${toneFromStatus(String(snapshot?.app?.auth?.status), true)}`}>
                  <div className="monitor-card__head">
                    <StatusDot tone={toneFromStatus(String(snapshot?.app?.auth?.status), true)} />
                    <span className="monitor-card__label">Auth</span>
                  </div>
                  <div className="monitor-card__value">{String(snapshot?.app?.auth?.mode ?? "—")}</div>
                  <div className="monitor-card__detail">{String(snapshot?.app?.auth?.status ?? "")}</div>
                </article>
                <article
                  className={`monitor-card monitor-card--${
                    snapshot?.app?.engine?.healthy === false ? "error" : toneFromStatus(String(snapshot?.app?.engine?.status))
                  }`}
                >
                  <div className="monitor-card__head">
                    <StatusDot
                      tone={
                        snapshot?.app?.engine?.healthy === false
                          ? "error"
                          : toneFromStatus(String(snapshot?.app?.engine?.status))
                      }
                    />
                    <span className="monitor-card__label">OpenCode engine</span>
                  </div>
                  <div className="monitor-card__value">
                    {snapshot?.app?.engine?.healthy ? "online" : String(snapshot?.app?.engine?.status ?? "—")}
                  </div>
                  <div className="monitor-card__detail">
                    {String(snapshot?.app?.engine?.host ?? "?")}:{String(snapshot?.app?.engine?.port ?? "?")}
                  </div>
                </article>
                <article className={`monitor-card monitor-card--${brain?.health_ok ? "ok" : brain ? "warn" : "idle"}`}>
                  <div className="monitor-card__head">
                    <StatusDot tone={brain?.health_ok ? "ok" : brain ? "warn" : "idle"} />
                    <span className="monitor-card__label">Brain</span>
                  </div>
                  <div className="monitor-card__value">{brain?.label || brain?.brain_id || "n/a"}</div>
                  <div className="monitor-card__detail">
                    {brain ? `${brain.mode} · ${brain.connection_state}` : "Not available"}
                  </div>
                </article>
                <article className={`monitor-card monitor-card--${budget ? "ok" : "idle"}`}>
                  <div className="monitor-card__head">
                    <StatusDot tone={budget ? "ok" : "idle"} />
                    <span className="monitor-card__label">Agent budget</span>
                  </div>
                  <div className="monitor-card__value">
                    {budget ? formatUsd(budget.budget_remaining_usd) : "n/a"}
                  </div>
                  <div className="monitor-card__detail">
                    {budget
                      ? `${formatUsd(budget.budget_spent_usd)} spent · ${formatNumber(budget.tokens_used)} tokens`
                      : "Sign in for budget"}
                  </div>
                  {budget ? (
                    <MeterBar
                      value={
                        budget.budget_total_usd > 0
                          ? (budget.budget_spent_usd / budget.budget_total_usd) * 100
                          : 0
                      }
                    />
                  ) : null}
                </article>
              </div>
            </Section>

            <Section title="Shell modes">
              <div className="monitor-mode-cards">
                <article className={`monitor-mode-card${shellMode === "dev" ? " monitor-mode-card--active" : ""}`}>
                  <div className="monitor-mode-card__name">Dev</div>
                  <div className="monitor-mode-card__copy">
                    {snapshot?.app?.shell_modes?.dev || "Full builder shell"}
                  </div>
                  {shellMode === "dev" ? <span className="monitor-pill monitor-pill--ok">Active</span> : null}
                </article>
                <article className={`monitor-mode-card${shellMode === "publish" ? " monitor-mode-card--active" : ""}`}>
                  <div className="monitor-mode-card__name">Publish</div>
                  <div className="monitor-mode-card__copy">
                    {snapshot?.app?.shell_modes?.publish || "Difference-filtered public shell"}
                  </div>
                  {shellMode === "publish" ? <span className="monitor-pill monitor-pill--ok">Active</span> : null}
                </article>
              </div>
              <div className="monitor-path-block">
                <div className="monitor-path-block__label">Project root</div>
                <code className="monitor-path-block__value">{snapshot?.app?.project_root || "—"}</code>
                <div className="monitor-path-block__label">Profile root</div>
                <code className="monitor-path-block__value">{snapshot?.app?.profile_root || "—"}</code>
              </div>
            </Section>
          </div>

          <Section count={formatBytes(appTotal)} title="App storage (JuLia / Fora data)">
            <p className="monitor-section__lede">
              Local profile data used by Fora — not the whole system disk. Sizes are approximate (shallow scan for live refresh).
            </p>
            <div className="monitor-roots">
              {(
                [
                  ["state", "State"],
                  ["cache", "Cache"],
                  ["sessions", "Sessions"],
                  ["files", "Files"],
                  ["visions", "Visions"],
                  ["logs", "Logs"],
                  ["packages_installed", "Packages installed"],
                  ["profile", "Whole profile"],
                ] as const
              ).map(([key, label]) => (
                <RootRow key={key} name={label} root={roots[key]} shareOf={appTotal || undefined} />
              ))}
            </div>
          </Section>
        </>
      ) : null}

      {tab === "system" ? (
        <>
          <section className="monitor-hero monitor-hero--3" aria-label="System metrics">
            <MetricCard
              detail={snapshot?.system?.hostname || "host"}
              label="Hostname"
              tone="ok"
              value={snapshot?.system?.hostname || "—"}
            />
            <MetricCard
              detail={`${formatBytes(disk?.free_bytes)} free of ${formatBytes(disk?.total_bytes)}`}
              label="Disk used"
              tone={disk ? diskTone : "idle"}
              value={disk ? `${Number(diskUsedPct).toFixed(1)}%` : "—"}
            >
              <MeterBar tone={diskTone} value={Number(diskUsedPct)} />
            </MetricCard>
            <MetricCard
              detail={
                memory?.percent != null
                  ? `${formatBytes(memory.used_bytes)} / ${formatBytes(memory.total_bytes)}`
                  : "RAM probe"
              }
              label="RAM used"
              tone={memTone}
              value={memory?.percent != null ? `${Number(memPct).toFixed(0)}%` : "—"}
            >
              <MeterBar tone={memTone} value={Number(memPct)} />
            </MetricCard>
          </section>

          <div className="monitor-columns">
            <Section title="System disk">
              <article className={`monitor-card monitor-card--${diskTone}`}>
                <div className="monitor-card__head">
                  <StatusDot tone={diskTone} />
                  <span className="monitor-card__label">Volume</span>
                  <span className={`monitor-pill monitor-pill--${diskTone}`}>{toneLabel(diskTone)}</span>
                </div>
                <div className="monitor-card__value">{disk ? `${Number(diskUsedPct).toFixed(1)}% used` : "—"}</div>
                <MeterBar tone={diskTone} value={Number(diskUsedPct)} />
                <div className="monitor-stat-grid">
                  <div>
                    <span className="monitor-stat-grid__k">Total</span>
                    <span className="monitor-stat-grid__v">{formatBytes(disk?.total_bytes)}</span>
                  </div>
                  <div>
                    <span className="monitor-stat-grid__k">Used</span>
                    <span className="monitor-stat-grid__v">{formatBytes(disk?.used_bytes)}</span>
                  </div>
                  <div>
                    <span className="monitor-stat-grid__k">Free</span>
                    <span className="monitor-stat-grid__v">{formatBytes(disk?.free_bytes)}</span>
                  </div>
                  <div>
                    <span className="monitor-stat-grid__k">Threshold</span>
                    <span className="monitor-stat-grid__v">{formatBytes(disk?.threshold_bytes)}</span>
                  </div>
                </div>
                <div className="monitor-card__meta">{disk?.mount_hint || "—"}</div>
              </article>
            </Section>

            <Section title="System memory">
              <article className={`monitor-card monitor-card--${memTone}`}>
                <div className="monitor-card__head">
                  <StatusDot tone={memTone} />
                  <span className="monitor-card__label">RAM</span>
                  <span className={`monitor-pill monitor-pill--${memTone}`}>{toneLabel(memTone)}</span>
                </div>
                <div className="monitor-card__value">
                  {memory?.percent != null ? `${Number(memPct).toFixed(0)}% used` : "Unavailable"}
                </div>
                <MeterBar tone={memTone} value={Number(memPct)} />
                <div className="monitor-stat-grid">
                  <div>
                    <span className="monitor-stat-grid__k">Total</span>
                    <span className="monitor-stat-grid__v">{formatBytes(memory?.total_bytes)}</span>
                  </div>
                  <div>
                    <span className="monitor-stat-grid__k">Used</span>
                    <span className="monitor-stat-grid__v">{formatBytes(memory?.used_bytes)}</span>
                  </div>
                  <div>
                    <span className="monitor-stat-grid__k">Available</span>
                    <span className="monitor-stat-grid__v">{formatBytes(memory?.available_bytes)}</span>
                  </div>
                  <div>
                    <span className="monitor-stat-grid__k">Source</span>
                    <span className="monitor-stat-grid__v">{memory?.source || "—"}</span>
                  </div>
                </div>
              </article>
            </Section>
          </div>

          <Section title="Why split App vs System?">
            <div className="monitor-callout">
              <p>
                <strong>App storage</strong> is JuLia/Fora profile data (state, cache, sessions, packages) — what the product owns.
              </p>
              <p>
                <strong>System disk / RAM</strong> is the whole machine volume and host memory — what the OS owns. A full disk kills the stack even if app data is tiny.
              </p>
            </div>
          </Section>
        </>
      ) : null}

      {tab === "signals" ? (
        <>
          <section className="monitor-hero monitor-hero--3" aria-label="Latency">
            <MetricCard
              detail={`avg ${formatMs(avgApi)} · target p95 ${slo?.latency_p95_target_ms ?? 750} ms`}
              label="API latency"
              tone={lastApi == null ? "checking" : lastApi > (slo?.latency_p95_target_ms ?? 750) ? "warn" : "ok"}
              value={formatMs(lastApi)}
            >
              <Sparkline
                tone={lastApi != null && lastApi > (slo?.latency_p95_target_ms ?? 750) ? "warn" : "ok"}
                values={apiHistory}
              />
            </MetricCard>
            <MetricCard
              detail="live OpenCode probe"
              label="Engine latency"
              tone={lastEngine == null ? "idle" : lastEngine > 1000 ? "warn" : "ok"}
              value={formatMs(lastEngine)}
            />
            <MetricCard
              detail="configured SLO"
              label="Availability target"
              tone="ok"
              value={slo?.availability_target_percent != null ? `${slo.availability_target_percent}%` : "—"}
            />
          </section>

          <div className="monitor-columns">
            <Section count={runtimeProbes.length} title="Runtime probes">
              <div className="monitor-grid">
                {runtimeProbes.map((row) => (
                  <article className={`monitor-card monitor-card--${row.tone}`} key={row.id}>
                    <div className="monitor-card__head">
                      <StatusDot tone={row.tone} />
                      <span className="monitor-card__label">{row.label}</span>
                      <span className={`monitor-pill monitor-pill--${row.tone}`}>{toneLabel(row.tone)}</span>
                    </div>
                    <div className="monitor-card__value">{row.value}</div>
                    <div className="monitor-card__detail">{row.detail}</div>
                  </article>
                ))}
              </div>
            </Section>
            <Section title="Observability">
              <ul className="monitor-flag-list">
                {[
                  ["request_ids", "request ids"],
                  ["structured_logs", "structured logs"],
                  ["central_logs_enabled", "central logs"],
                  ["dashboard_stack_enabled", "dashboard stack"],
                  ["error_tracking_enabled", "error tracking"],
                ].map(([key, label]) => (
                  <li className={obs?.[key] ? "is-on" : "is-off"} key={key}>
                    {label}
                  </li>
                ))}
              </ul>
              <div className="monitor-card__meta" style={{ marginTop: 10 }}>
                metrics {String((slo?.source_of_truth as Record<string, string> | undefined)?.metrics || obs?.metrics_path || "/metrics")}
              </div>
            </Section>
          </div>

          <Section count={probes.length} title="All probes">
            <div className="monitor-table-wrap">
              <table className="monitor-table">
                <thead>
                  <tr>
                    <th>Status</th>
                    <th>Scope</th>
                    <th>Signal</th>
                    <th>Value</th>
                    <th>Detail</th>
                    <th>Latency</th>
                  </tr>
                </thead>
                <tbody>
                  {probes.map((row) => (
                    <tr key={row.id}>
                      <td>
                        <span className={`monitor-pill monitor-pill--${row.tone}`}>
                          <StatusDot tone={row.tone} />
                          {toneLabel(row.tone)}
                        </span>
                      </td>
                      <td className="monitor-table__name">{row.scope}</td>
                      <td className="monitor-table__name">{row.label}</td>
                      <td className="monitor-table__value">{row.value}</td>
                      <td className="monitor-table__detail">{row.detail}</td>
                      <td className="monitor-table__ms">{formatMs(row.latencyMs)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Section>
        </>
      ) : null}
    </div>
  );
}
